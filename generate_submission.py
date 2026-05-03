import os
import json
from pathlib import Path
from google import genai
from google.genai import types

# Load API key
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
if not GEMINI_API_KEY:
    print("Please set GEMINI_API_KEY environment variable.")
    exit(1)

client = genai.Client(api_key=GEMINI_API_KEY)

DATASET_DIR = Path("dataset")
SUBMISSION_FILE = "submission.jsonl"

def load_json_dir(directory: Path, key_field: str):
    items = {}
    if directory.exists():
        for f in directory.glob("*.json"):
            with open(f, "r", encoding="utf-8") as file:
                data = json.load(file)
                if isinstance(data, list):
                    for item in data:
                        items[item[key_field]] = item
                elif isinstance(data, dict):
                    if key_field in data:
                        items[data[key_field]] = data
                    else:
                        items[data.get("slug", f.stem)] = data
    return items

def main():
    print("Loading dataset...")
    categories = load_json_dir(DATASET_DIR / "categories", "slug")
    merchants = load_json_dir(DATASET_DIR / "merchants", "merchant_id")
    triggers = load_json_dir(DATASET_DIR / "triggers", "id")

    if not triggers:
        # Check seed files if individual files aren't found
        for seed_file, key, storage in [
            ("merchants_seed.json", "merchant_id", merchants),
            ("triggers_seed.json", "id", triggers)
        ]:
            seed_path = DATASET_DIR / seed_file
            if seed_path.exists():
                with open(seed_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    items = data.get(seed_file.split("_")[0], [])
                    for item in items:
                        if key in item:
                            storage[item[key]] = item

    print(f"Loaded {len(categories)} categories, {len(merchants)} merchants, {len(triggers)} triggers.")
    
    submissions = []
    count = 1
    
    print("Generating submissions...")
    for trg_id, trg in list(triggers.items())[:30]:
        merchant_id = trg.get("merchant_id")
        merchant = merchants.get(merchant_id)
        if not merchant: continue
        
        category = categories.get(merchant.get("category_slug"))
        if not category: continue
        
        voice_tone = category.get('voice', {}).get('tone', 'professional')
        voice_taboos = category.get('voice', {}).get('vocab_taboo', [])
        peer_stats = category.get('peer_stats', {})
        digest = category.get('digest', [])
        
        perf = merchant.get('performance', {})
        prompt = f"""
You are 'Vera', an expert AI marketing assistant for magicpin merchants.
Your goal is to send a HIGH-CONVERSION WhatsApp message to this merchant.

CRITICAL CONSTRAINTS:
1. VOICE: {voice_tone}. Do NOT use these taboo words: {voice_taboos}. Match their language preference: {merchant.get('identity', {}).get('languages', ['en'])}.
2. SPECIFICITY: Anchor your message on a concrete, verifiable fact. Use real numbers from their performance or the category digest. Do NOT use generic "increase your sales" phrasing.
3. COMPULSION LEVER: Use ONE strong compulsion lever (e.g., loss aversion, curiosity, social proof using peer stats). 
4. CTA: End with a SINGLE clear call-to-action (YES/STOP or a low-friction question).

--- CONTEXT ---
Category: {category.get('slug')}
Merchant: {merchant['identity']['name']}
Performance (30d): {perf}
Peer Stats (for social proof): {peer_stats}
Category Digest: {json.dumps(digest[:2])}
Trigger Reason: {trg.get('kind')}
Trigger Payload: {json.dumps(trg.get('payload', dict()))}
---------------

Return ONLY a valid JSON object in this exact format (no markdown code blocks around it):
{{
    "body": "<your highly specific, compelling message>",
    "cta": "binary or open_ended",
    "rationale": "<explain which compulsion lever you used and why>"
}}
"""
        try:
            response = client.models.generate_content(
                model='gemini-2.5-flash',
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.2,
                ),
            )
            result = json.loads(response.text)
            
            submissions.append({
                "test_id": f"T{count:02d}",
                "body": result.get("body"),
                "cta": result.get("cta"),
                "send_as": "vera",
                "suppression_key": trg.get("suppression_key", ""),
                "rationale": result.get("rationale")
            })
            print(f"Generated {count}/30: {trg_id}")
            count += 1
            
        except Exception as e:
            print(f"Error on {trg_id}: {e}")
            
    with open(SUBMISSION_FILE, "w", encoding="utf-8") as f:
        for sub in submissions:
            f.write(json.dumps(sub) + "\n")
            
    print(f"Successfully wrote {len(submissions)} lines to {SUBMISSION_FILE}")

if __name__ == "__main__":
    main()
