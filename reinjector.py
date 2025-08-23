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

def find_object_and_replace(script_content, entry, translations):
    """
    Finds a JSON object string by its ID, programmatically determining its boundaries,
    and replaces the 'English' value within it.
    """
    original_id = entry['original_id']

    # 1. Find the unique ID string
    id_pattern = r'\\"ID\\":\s*\\"' + re.escape(original_id) + r'\\"'
    id_match = re.search(id_pattern, script_content)
    if not id_match:
        print(f"Warning: Could not find ID {original_id}")
        return script_content, False

    # 2. Find the start of the object by searching backwards for '{'
    obj_start_pos = script_content.rfind('{', 0, id_match.start())
    if obj_start_pos == -1:
        print(f"Warning: Could not find object start for ID {original_id}")
        return script_content, False

    # 3. Find the end of the object by counting braces
    open_braces = 0
    obj_end_pos = -1
    for i in range(obj_start_pos, len(script_content)):
        char = script_content[i]
        # We need to be careful not to count braces inside string values
        # A simple way is to check if the brace is preceded by an even number of backslashes
        if char == '{':
            open_braces += 1
        elif char == '}':
            open_braces -= 1

        if open_braces == 0:
            obj_end_pos = i
            break

    if obj_end_pos == -1:
        print(f"Warning: Could not find object end for ID {original_id}")
        return script_content, False

    original_object_str = script_content[obj_start_pos : obj_end_pos + 1]

    # 4. Reconstruct and escape the new English text
    new_english_text = reconstruct_text(entry['structure'], entry['segment_ids'], translations)
    new_english_escaped = new_english_text.replace('"', '\\"')

    # 5. Replace the English value within the found object string
    english_pattern = re.compile(r'(\\"English\\":\s*\\")(.*?)(\\"(?=,|}))')
    if english_pattern.search(original_object_str):
        new_object_str = english_pattern.sub(
            r'\1' + new_english_escaped + r'\3',
            original_object_str,
            1
        )
        # Replace the entire object string in the script content
        new_script_content = script_content.replace(original_object_str, new_object_str)
        return new_script_content, True
    else:
        # This can happen if an entry from metadata has no English key, which shouldn't occur
        return script_content, False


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
            continue

        script_content = script_match.group(1)

        content_changed = False
        for entry in entries:
            script_content, changed = find_object_and_replace(script_content, entry, translations)
            if changed:
                content_changed = True

        if content_changed:
            new_full_content = current_content[:script_match.start(1)] + script_content + current_content[script_match.end(1):]
            relative_path = os.path.relpath(filepath, INPUT_DIR)
            output_path = os.path.join(OUTPUT_DIR, relative_path)
            os.makedirs(os.path.dirname(output_path), exist_ok=True)

            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(new_full_content)
            print(f"Successfully processed and saved to {output_path}")

if __name__ == '__main__':
    main()
