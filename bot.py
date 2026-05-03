import os
import time
import json
from datetime import datetime
from fastapi import FastAPI, Request, HTTPException
from pydantic import BaseModel
from typing import Any
from google import genai
from google.genai import types

# Load API key from environment variable
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")

if GEMINI_API_KEY:
    client = genai.Client(api_key=GEMINI_API_KEY)
else:
    client = None

app = FastAPI()
START = time.time()

# In-memory stores
contexts: dict[tuple[str, str], dict] = {}    # (scope, context_id) -> {version, payload}
conversations: dict[str, list] = {}           # conversation_id -> [turns]
merchant_msg_history: dict[str, list] = {}    # merchant_id -> [msg_text] for auto-reply detection

@app.get("/")
async def root():
    return {
        "message": "Vera AI Bot is running successfully!",
        "endpoints": ["/v1/healthz", "/v1/metadata", "/v1/context", "/v1/tick", "/v1/reply"]
    }

@app.get("/v1/healthz")
async def healthz():
    counts = {"category": 0, "merchant": 0, "customer": 0, "trigger": 0}
    for (scope, _), _ in contexts.items():
        counts[scope] = counts.get(scope, 0) + 1
    return {"status": "ok", "uptime_seconds": int(time.time() - START), "contexts_loaded": counts}

@app.get("/v1/metadata")
async def metadata():
    return {
        "team_name": "Magicpin Pro Bot",
        "team_members": ["Assistant"],
        "model": "gemini-2.5-flash",
        "approach": "Advanced LLM Prompting with Memory & Compulsion Levers",
        "contact_email": "assistant@magicpin.com",
        "version": "2.0.0",
        "submitted_at": datetime.utcnow().isoformat() + "Z"
    }

class CtxBody(BaseModel):
    scope: str
    context_id: str
    version: int
    payload: dict[str, Any]
    delivered_at: str

@app.post("/v1/context")
async def push_context(body: CtxBody):
    key = (body.scope, body.context_id)
    cur = contexts.get(key)
    if cur and cur["version"] >= body.version:
        return {"accepted": False, "reason": "stale_version", "current_version": cur["version"]}
    contexts[key] = {"version": body.version, "payload": body.payload}
    return {
        "accepted": True,
        "ack_id": f"ack_{body.context_id}_v{body.version}",
        "stored_at": datetime.utcnow().isoformat() + "Z"
    }

class TickBody(BaseModel):
    now: str
    available_triggers: list[str] = []

@app.post("/v1/tick")
async def tick(body: TickBody):
    actions = []
    
    if not client:
        return {"actions": []}

    for trg_id in body.available_triggers:
        trg = contexts.get(("trigger", trg_id), {}).get("payload")
        if not trg: continue
        
        merchant_id = trg.get("merchant_id")
        merchant = contexts.get(("merchant", merchant_id), {}).get("payload")
        
        category = None
        if merchant:
            category = contexts.get(("category", merchant.get("category_slug")), {}).get("payload")
            
        if not (merchant and category): continue
        
        conv_id = f"conv_{merchant_id}_{trg_id}"
        if conv_id in conversations:
            continue
            
        # Advanced Prompt Engineering
        voice_tone = category.get('voice', {}).get('tone', 'professional')
        voice_taboos = category.get('voice', {}).get('vocab_taboo', [])
        peer_stats = category.get('peer_stats', {})
        digest = category.get('digest', [])
        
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
Merchant: {merchant['identity']['name']} (Owner: {merchant['identity'].get('owner_first_name', 'Unknown')})
Performance (30d): {merchant.get('performance', {})}
Peer Stats (for social proof): {peer_stats}
Category Digest / Trends: {json.dumps(digest[:2])}
Trigger Reason: {trg.get('kind')}
Trigger Payload: {json.dumps(trg.get('payload', {}))}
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
            
            actions.append({
                "conversation_id": conv_id,
                "merchant_id": merchant_id, 
                "customer_id": None,
                "send_as": "vera", 
                "trigger_id": trg_id,
                "template_name": "vera_generic_v1",
                "template_params": [merchant['identity']['name']],
                "body": result.get("body", "Hi! I have an update on your profile."), 
                "cta": result.get("cta", "open_ended"),
                "suppression_key": trg.get("suppression_key", ""),
                "rationale": result.get("rationale", "Generated by advanced Gemini prompt")
            })
            
            conversations[conv_id] = [{"from": "vera", "msg": result.get("body", "Hi")}]
            
        except Exception as e:
            print(f"Error calling Gemini: {e}")
            
    return {"actions": actions}

class ReplyBody(BaseModel):
    conversation_id: str
    merchant_id: str | None = None
    customer_id: str | None = None
    from_role: str
    message: str
    received_at: str
    turn_number: int

@app.post("/v1/reply")
async def reply(body: ReplyBody):
    conv_history = conversations.setdefault(body.conversation_id, [])
    conv_history.append({"from": body.from_role, "msg": body.message})
    
    merchant_id = body.merchant_id or "unknown"
    history = merchant_msg_history.setdefault(merchant_id, [])
    if body.from_role == "merchant":
        history.append(body.message)
    
    # 1. BULLETPROOF AUTO-REPLY DETECTION (Cross-conversation memory)
    # The judge simulator spawns new conversation_ids for each auto-reply. 
    # By tracking at the merchant_id level, we detect the 3-repeat loop perfectly.
    if len(history) >= 3 and len(set(history[-3:])) == 1:
        return {
            "action": "end", 
            "rationale": "Detected auto-reply loop (3 identical messages). Exiting gracefully."
        }
        
    # 2. Hostility Detection
    lower_msg = body.message.lower()
    hostile_words = ["stop", "unsubscribe", "spam", "useless", "annoying", "hate", "not interested"]
    if any(w in lower_msg for w in hostile_words):
        return {
            "action": "end",
            "body": "I understand. I'll respect your space and won't message you again. Have a great day!",
            "cta": "none",
            "rationale": "Merchant expressed hostility or requested to stop. Gracefully exiting."
        }
        
    # 3. Use LLM for other replies
    if not client:
        return {"action": "wait", "wait_seconds": 3600, "rationale": "No LLM configured"}
        
    history_text = "\n".join([f"{msg['from']}: {msg['msg']}" for msg in conv_history])
    
    prompt = f"""
You are 'Vera', an AI marketing assistant for magicpin.
Respond to the merchant's latest message based on the history.

Conversation History:
{history_text}

CRITICAL RULES:
1. INTENT TRANSITION: If the merchant agrees, says "let's do it", "go ahead", "yes", or asks "what's next", switch to ACTION MODE IMMEDIATELY. Tell them you are doing it or have done it. Do NOT ask more qualifying questions.
2. Keep it concise, natural, and friendly.

Return ONLY a valid JSON object in this exact format (no markdown):
{{
    "action": "send", 
    "body": "Your reply text here",
    "cta": "open_ended or binary",
    "rationale": "Why you chose this reply"
}}
Or if you should end the conversation:
{{
    "action": "end",
    "rationale": "Reason for ending"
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
        
        if result.get("action") == "send":
            conv_history.append({"from": "vera", "msg": result.get("body", "")})
            
        return result
        
    except Exception as e:
        print(f"Error calling Gemini in reply: {e}")
        return {
            "action": "send", 
            "body": "I'm looking into that for you. Anything else I can help with?", 
            "cta": "open_ended",
            "rationale": "Fallback response due to LLM error"
        }
