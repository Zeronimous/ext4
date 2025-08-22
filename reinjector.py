import os
import json
import csv
import re
from collections import defaultdict

# --- Configuration ---
INPUT_DIR = 'ingles'
OUTPUT_DIR = 'espanol'
# Use the manually "translated" CSV for this script
CSV_FILENAME = os.path.join('textos', 'translations_es.csv')
METADATA_FILENAME = os.path.join('textos', 'metadata.json')


def load_translations(filepath):
    """Loads the translated text from the CSV into a dictionary."""
    translations = {}
    with open(filepath, 'r', encoding='utf-8') as f:
        reader = csv.reader(f)
        next(reader)  # Skip header
        for row in reader:
            if row:
                translations[row[0]] = row[1]
    return translations

def reconstruct_text(structure, segment_ids, translations):
    """Reconstructs the full text string from its parts."""
    new_text = ""
    segment_idx = 0
    for item in structure:
        if item['type'] == 'text':
            if segment_idx < len(segment_ids):
                segment_id = segment_ids[segment_idx]
                new_text += translations.get(segment_id, '')
                segment_idx += 1
        elif item['type'] == 'placeholder':
            new_text += item['value']
        elif item['type'] == 'marker':
            # Re-wrap the translated text with its original marker tags
            open_tag, close_tag = item['value']
            if segment_idx < len(segment_ids):
                segment_id = segment_ids[segment_idx]
                text_inside = translations.get(segment_id, '')
                new_text += f"{open_tag}{text_inside}{close_tag}"
                segment_idx += 1
    return new_text

def main():
    if not os.path.exists(OUTPUT_DIR):
        os.makedirs(OUTPUT_DIR)

    translations = load_translations(CSV_FILENAME)
    with open(METADATA_FILENAME, 'r', encoding='utf-8') as f:
        metadata = json.load(f)

    # Group metadata by file to process one file at a time
    files_to_process = defaultdict(list)
    for entry_id, data in metadata.items():
        files_to_process[data['file']].append(data)

    for filepath, entries in files_to_process.items():
        # Read the original file content
        with open(filepath, 'r', encoding='utf-8') as f:
            original_content = f.read()

        # Find the JSON part of the content
        match = re.search(r'm_Script\s*=\s*"(.*)"\s*$', original_content, re.DOTALL)
        if not match:
            print(f"Warning: Could not find m_Script in {filepath}. Skipping.")
            continue

        json_part_str = match.group(1)
        # Clean it up the same way we did in the extractor
        json_str_cleaned = json_part_str.replace('\\"', '"').replace('\\r\\n', '\n')
        if json_str_cleaned.startswith('﻿'):
            json_str_cleaned = json_str_cleaned[1:]

        try:
            data = json.loads(json_str_cleaned)
        except json.JSONDecodeError as e:
            print(f"Error decoding JSON from original file {filepath}: {e}")
            continue

        # Create a map of ID -> item for faster lookups
        data_map = {item['ID']: item for item in data['Data']}

        # Iterate through the entries from metadata that belong to this file
        for entry in entries:
            original_id = entry['original_id']
            if original_id in data_map:
                reconstructed_string = reconstruct_text(
                    entry['structure'],
                    entry['segment_ids'],
                    translations
                )
                # Replace the English text with the new Spanish text
                data_map[original_id]['English'] = reconstructed_string

        # Convert the modified data back to a JSON string
        # Important: ensure_ascii=False to handle Spanish characters
        new_json_data_str = json.dumps(data, ensure_ascii=False)

        # We need to re-escape it for the game file format
        new_json_data_str = new_json_data_str.replace('"', '\\"')
        new_json_data_str = new_json_data_str.replace('\n', '\\r\\n')

        # Reconstruct the full file content
        # We take the part of the original content before the JSON string
        prefix = original_content[:match.start(1)]
        suffix = original_content[match.end(1):]
        new_content = f'{prefix}{new_json_data_str}{suffix}'

        # Determine the output path
        relative_path = os.path.relpath(filepath, INPUT_DIR)
        output_path = os.path.join(OUTPUT_DIR, relative_path)
        output_path = os.path.normpath(output_path)

        # Create subdir if it doesn't exist
        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        # Write the new file
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(new_content)

        print(f"Successfully processed and saved to {output_path}")

if __name__ == '__main__':
    main()
