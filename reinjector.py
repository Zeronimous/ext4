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

def find_json_object_str(content, item_id):
    """
    Finds the string representation of a JSON object containing a specific ID.
    This is brittle but avoids full JSON parsing.
    """
    # Regex to find a JSON object with a specific ID.
    # It looks for '{"ID":"<item_id>"' and captures until it finds a '}'
    # that properly closes the object. It handles nested {} within string values.
    # This is not a perfect JSON parser but should work for the given structure.
    pattern = re.compile(
        r'\{\s*\\"ID\\":\s*\\"' + re.escape(item_id) + r'\\".*?\}',
        re.DOTALL
    )
    match = pattern.search(content)
    if match:
        return match.group(0)
    return None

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

        # Find the full m_Script content string
        script_match = re.search(r'm_Script\s*=\s*"(.*)"\s*$', current_content, re.DOTALL)
        if not script_match:
            print(f"Warning: Could not find m_Script in {filepath}. Skipping.")
            continue

        script_content = script_match.group(1)

        for entry in entries:
            original_id = entry['original_id']

            # Reconstruct the new translated string
            new_english_text = reconstruct_text(
                entry['structure'],
                entry['segment_ids'],
                translations
            )
            # Escape quotes for injection into the JSON string
            new_english_escaped = new_english_text.replace('"', '\\"')

            # Find the original object string within the script content
            # We need to look inside the already-escaped string from the file
            escaped_id_str = original_id.replace('"', '\\"')

            # This regex is tricky. It needs to match the escaped JSON format.
            # It looks for {\"ID\":\"...\", ... \"English\":\"...\" ... }
            obj_pattern = re.compile(
                r'\{\s*\\"ID\\":\s*\\"' + re.escape(escaped_id_str) +
                r'\\",.*?"English\\":\s*\\"(.*?)\\",.*?\}'
            )

            obj_match = obj_pattern.search(script_content)

            if not obj_match:
                # Fallback for entries that might be last and not have a trailing comma
                obj_pattern_end = re.compile(
                    r'\{\s*\\"ID\\":\s*\\"' + re.escape(escaped_id_str) +
                    r'\\",.*?"English\\":\s*\\"(.*?)\\"\}'
                )
                obj_match = obj_pattern_end.search(script_content)

            if obj_match:
                original_object_str = obj_match.group(0)

                # Replace the English part inside the matched object string
                # We can't just replace the capture group, as it doesn't have the quotes.
                # Let's find the english part and replace it.
                english_pattern = re.compile(r'(\\"English\\":\s*\\")(.*?)(\\")')
                new_object_str = english_pattern.sub(r'\1' + new_english_escaped + r'\3', original_object_str, 1)

                # Replace the old object string with the new one in the main script content
                script_content = script_content.replace(original_object_str, new_object_str)
            else:
                print(f"Warning: Could not find object with ID {original_id} in {filepath}")

        # Rebuild the entire file content
        new_full_content = current_content[:script_match.start(1)] + script_content + current_content[script_match.end(1):]

        # Determine output path and save
        relative_path = os.path.relpath(filepath, INPUT_DIR)
        output_path = os.path.join(OUTPUT_DIR, relative_path)
        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(new_full_content)

        print(f"Successfully processed and saved to {output_path}")

if __name__ == '__main__':
    main()
