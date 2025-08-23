import os
import json
import csv
import re
from collections import defaultdict

# --- Configuration ---
INPUT_DIR = 'ingles'
OUTPUT_DIR = 'espanol'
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

    files_to_process = defaultdict(list)
    for data in metadata.values():
        files_to_process[data['file']].append(data)

    for filepath, entries in files_to_process.items():
        with open(filepath, 'r', encoding='utf-8') as f:
            current_content = f.read()

        script_match = re.search(r'm_Script\s*=\s*"(.*)"\s*$', current_content, re.DOTALL)
        if not script_match:
            print(f"Warning: Could not find m_Script in {filepath}. Skipping.")
            continue

        script_content = script_match.group(1)
        original_script_content = script_content

        for entry in entries:
            original_id = entry['original_id']

            new_english_text = reconstruct_text(
                entry['structure'],
                entry['segment_ids'],
                translations
            )
            new_english_escaped = new_english_text.replace('"', '\\"')

            # Regex to find the JSON object containing the ID.
            # It looks for {\"ID\":\"<id>\" ... } or {..., \"ID\":\"<id>\" ...}
            # It assumes object values don't contain '{' or '}' characters.
            obj_pattern = re.compile(
                r'\{[^{}]*\\"ID\\":\s*\\"' + re.escape(original_id) + r'\\"[^{}]*\}'
            )
            obj_match = obj_pattern.search(script_content)

            if obj_match:
                original_object_str = obj_match.group(0)

                # Regex to find the English key and value within the object string
                english_pattern = re.compile(r'(\\"English\\":\s*\\")(.*?)(\\"(?=,|}))')

                if english_pattern.search(original_object_str):
                    new_object_str = english_pattern.sub(
                        r'\1' + new_english_escaped + r'\3',
                        original_object_str,
                        1
                    )
                    script_content = script_content.replace(original_object_str, new_object_str)
                else:
                    print(f"Warning: Found object for ID {original_id} but it has no 'English' key.")
            else:
                print(f"Warning: Could not find object with ID {original_id} in {filepath}")

        # Only replace the script content if it has changed
        if script_content != original_script_content:
            new_full_content = current_content.replace(original_script_content, script_content)

            relative_path = os.path.relpath(filepath, INPUT_DIR)
            output_path = os.path.join(OUTPUT_DIR, relative_path)
            os.makedirs(os.path.dirname(output_path), exist_ok=True)

            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(new_full_content)

            print(f"Successfully processed and saved to {output_path}")

if __name__ == '__main__':
    main()
