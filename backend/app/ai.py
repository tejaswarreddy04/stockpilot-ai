"""AI explanation only. Receives structured quant payload, returns validated explanation.
Never mutates signals. Falls back to deterministic template when no key / failure."""
import json, urllib.request
from .config import settings

SYSTEM = ("You explain a deterministic quantitative stock analysis in plain language. "
"You must ONLY use the structured data provided. Do not invent prices, do not recommend overriding risk limits, "
"do not guarantee returns. Return JSON with keys: summary, why_selected, why_delayed, capital_explanation, risks, invalidation, next_action.")

def deterministic_explanation(payload):
    ev=payload.get("evaluation",{}); ind=payload.get("indicators",{}); sizing=payload.get("sizing") or {}
    status=ev.get("status"); score=payload.get("score")
    why=[]
    for r in (ev.get("reasons") or []): why.append(str(r))
    risks=[str(x) for x in (ev.get("risks") or [])]
    if status=="BUY_CANDIDATE":
        summary=f"{payload.get('symbol')} is a {ev.get('strategy')} BUY CANDIDATE (score {score}/100, {payload.get('classification')}). Entry requires your explicit approval in the Approval Centre — nothing is auto-executed."
        delayed="Entry condition is currently satisfied on the latest verified bar; approval still requires revalidation of price, cash and risk."
    elif status=="WAIT_FOR_ENTRY":
        summary=f"{payload.get('symbol')} scores {score}/100 ({payload.get('classification')}) but the {ev.get('strategy')} entry is NOT yet triggered."
        delayed="; ".join([str(r) for r in (ev.get("risks") or [])]) or "Trigger conditions are not all met yet."
    elif status=="AVOID":
        summary=f"{payload.get('symbol')} is AVOID (score {score}/100). A high score alone never triggers a buy; here conditions fail."
        delayed="Avoid unless trend/trigger structure changes and is re-evaluated on fresh data."
    else:
        summary=f"{payload.get('symbol')}: status {status}, score {score}/100."
        delayed="See structured reasons and risks."
    cap="No sizing computed." if not sizing else (sizing.get("reason") if not sizing.get("valid") else f"Quantity {sizing.get('quantity')} uses ₹{sizing.get('capital_required')} of capital with maximum planned loss ₹{sizing.get('max_planned_loss')} (risk budget ₹{sizing.get('risk_budget')}).")
    return {"provider":"deterministic-template","summary":summary,"why_selected":why,"why_delayed":delayed,"capital_explanation":cap,
            "risks":risks,"invalidation":[str(x) for x in (ev.get("invalidation") or [])],"next_action":"Review the structured evidence, then approve/reject explicitly in Approval Centre if you wish to paper-trade." if status=="BUY_CANDIDATE" else "Wait for trigger or re-scan on fresh data. Do not treat WAIT as BUY."}

def validate_ai_output(obj):
    if not isinstance(obj, dict): return None
    keys=["summary","why_selected","why_delayed","capital_explanation","risks","invalidation","next_action"]
    if not all(k in obj for k in keys): return None
    out={"provider":f"ai:{settings.ai_model}"}
    for k in keys:
        v=obj[k]
        out[k]=v if isinstance(v,(str,list)) else str(v)
    out["why_selected"]=out["why_selected"] if isinstance(out["why_selected"],list) else [str(out["why_selected"])]
    out["risks"]=out["risks"] if isinstance(out["risks"],list) else [str(out["risks"])]
    out["invalidation"]=out["invalidation"] if isinstance(out["invalidation"],list) else [str(out["invalidation"])]
    return out

def explain(payload):
    if not settings.ai_api_key:
        return deterministic_explanation(payload)
    try:
        body=json.dumps({"model":settings.ai_model,"temperature":0.2,"response_format":{"type":"json_object"},
            "messages":[{"role":"system","content":SYSTEM},{"role":"user","content":json.dumps(payload)[:12000]}]}).encode()
        req=urllib.request.Request(settings.ai_base_url+"/chat/completions", data=body, headers={"Authorization":f"Bearer {settings.ai_api_key}","Content-Type":"application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            data=json.loads(r.read().decode())
        text=data["choices"][0]["message"]["content"]
        parsed=json.loads(text)
        validated=validate_ai_output(parsed)
        return validated or deterministic_explanation(payload)
    except Exception:
        return deterministic_explanation(payload)
