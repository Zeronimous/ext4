import os
import json
import csv
import re

# --- Configuration ---
INPUT_DIR = 'ingles'
OUTPUT_DIR = 'textos'
CSV_FILENAME = os.path.join(OUTPUT_DIR, 'translations.csv')
METADATA_FILENAME = os.path.join(OUTPUT_DIR, 'metadata.json')

# Markers to split the text by
MARKERS = [
    'T', 'A', 'i', 'R', 'B', 'P', 'R2', 'W', 'G', 'Y'
]
# The user also specified markers with braces.
# We need a separate regex for them because they are not simple tags.
BRACE_MARKER_REGEX = re.compile(r'(?P<brace_open>\{i\})(?P<brace_text>.*?)(?P<brace_close>\{/i\})')
# Regex for color tags like <color=#ff003c>
COLOR_MARKER_REGEX = re.compile(r'(?P<color_open><color=#[0-9a-fA-F]{6}>)(?P<color_text>.*?)(?P<color_close></color>)')
# Combined regex for all markers
MARKER_TAGS_REGEX = '|'.join(MARKERS)
MARKER_REGEX = re.compile(rf'(?P<generic_open><(?P<generic_tag>{MARKER_TAGS_REGEX})>)(?P<generic_text>.*?)(?P<generic_close></(?P=generic_tag)>)')

# Regex for placeholders like {p1} or {name}
PLACEHOLDER_REGEX = re.compile(r'(\{[a-zA-Z0-9_]+\})')
# Regex to identify texts that are ONLY a placeholder, to be ignored
IGNORE_REGEX = re.compile(r'^{\s*[a-zA-Z0-9_]+\s*}$')

def clean_json_string(text):
    """
    Cleans the raw string from the .txt file to make it valid JSON.
    """
    # Find the start of the JSON data
    match = re.search(r'm_Script\s*=\s*"(.*)"\s*$', text, re.DOTALL)
    if not match:
        return None

    json_str = match.group(1)

    # The file content has escaped quotes (\\\") and newlines (\\r\\n).
    # We need to unescape them for the Python JSON parser.
    json_str = json_str.replace('\\"', '"')
    json_str = json_str.replace('\\r\\n', '\n')

    # Remove the BOM character if it exists at the beginning.
    if json_str.startswith('﻿'):
        json_str = json_str[1:]

    return json_str


def process_text(text):
    """
    Processes a single English text string, splitting it by markers and placeholders.
    Returns a list of segments and a list of delimiters (markers/placeholders).
    """
    delimiters = []
    # Find all placeholders
    for match in PLACEHOLDER_REGEX.finditer(text):
        delimiters.append({'type': 'placeholder', 'value': match.group(1), 'start': match.start(), 'end': match.end()})

    # Find all markers
    all_markers_regex = re.compile(f'{BRACE_MARKER_REGEX.pattern}|{COLOR_MARKER_REGEX.pattern}|{MARKER_REGEX.pattern}')
    for match in all_markers_regex.finditer(text):
        if match.lastgroup.startswith('brace'):
            delimiters.append({
                'type': 'marker',
                'value': (match.group('brace_open'), match.group('brace_close')),
                'text': match.group('brace_text'),
                'start': match.start(), 'end': match.end()
            })
        elif match.lastgroup.startswith('color'):
            delimiters.append({
                'type': 'marker',
                'value': (match.group('color_open'), match.group('color_close')),
                'text': match.group('color_text'),
                'start': match.start(), 'end': match.end()
            })
        else: # Generic marker
            delimiters.append({
                'type': 'marker',
                'value': (match.group('generic_open'), match.group('generic_close')),
                'text': match.group('generic_text'),
                'start': match.start(), 'end': match.end()
            })

    delimiters.sort(key=lambda x: x['start'])

    segments = []
    structure = []
    last_index = 0

    for delim in delimiters:
        # Add text before the delimiter
        if delim['start'] > last_index:
            pre_text = text[last_index:delim['start']]
            if pre_text:
                segments.append(pre_text)
                structure.append({'type': 'text'})

        # Add the delimiter itself to the structure
        structure.append({'type': delim['type'], 'value': delim['value']})
        if delim['type'] == 'marker':
            segments.append(delim['text'])

        last_index = delim['end']

    # Add any remaining text after the last delimiter
    if last_index < len(text):
        post_text = text[last_index:]
        if post_text or not segments: # Also add if it's the only thing
            segments.append(post_text)
            structure.append({'type': 'text'})

    # If after all that, segments are empty but the original text was not, it's a simple string.
    if not segments and text:
        segments.append(text)
        structure.append({'type': 'text'})

    return segments, structure


def main():
    if not os.path.exists(OUTPUT_DIR):
        os.makedirs(OUTPUT_DIR)

    all_csv_rows = []
    all_metadata = {}
    entry_counter = 1

    for root, _, files in os.walk(INPUT_DIR):
        for filename in files:
            if not filename.endswith('.txt'):
                continue

            filepath = os.path.join(root, filename)

            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read()

            cleaned_json_str = clean_json_string(content)
            if not cleaned_json_str:
                print(f"Could not find JSON in {filepath}")
                continue

            try:
                data = json.loads(cleaned_json_str)
            except json.JSONDecodeError as e:
                print(f"Error decoding JSON from {filepath}: {e}")
                continue

            for item in data.get('Data', []):
                item_id = item.get('ID')
                english_text = item.get('English')

                if not item_id or not english_text:
                    continue

                # Rule: Ignore if it's only a placeholder
                if IGNORE_REGEX.match(english_text):
                    continue

                segments, structure = process_text(english_text)

                if not segments:
                    continue

                metadata_entry = {
                    'file': filepath,
                    'original_id': item_id,
                    'structure': structure,
                    'segment_ids': []
                }

                for i, segment in enumerate(segments):
                    csv_id = f"{entry_counter}"
                    if len(segments) > 1:
                        csv_id = f"{entry_counter}_{i+1}"

                    all_csv_rows.append([csv_id, segment])
                    metadata_entry['segment_ids'].append(csv_id)

                all_metadata[entry_counter] = metadata_entry
                entry_counter += 1


    # Write CSV file
    with open(CSV_FILENAME, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(['ID', 'English Text'])
        writer.writerows(all_csv_rows)

    # Write Metadata file
    with open(METADATA_FILENAME, 'w', encoding='utf-8') as metafile:
        json.dump(all_metadata, metafile, indent=4)

    print(f"Extraction complete.")
    print(f"CSV saved to {CSV_FILENAME}")
    print(f"Metadata saved to {METADATA_FILENAME}")


if __name__ == '__main__':
    main()
