"""Offline first-turn intent baseline against the 300 gold-labelled cases."""
import json,sys,zipfile,collections
from app.agent import classify
pack=sys.argv[1]
with zipfile.ZipFile(pack) as z:
 rows=[json.loads(x) for x in z.read("sample_conversations.jsonl").decode().splitlines() if x.strip()]
counts=collections.Counter(); correct=0
for row in rows:
 gold=row["gold"]["action"]; turns=row["customer_turns"]
 pred="no_reply" if not turns else classify(turns[0])
 correct += pred==gold
 counts[(gold,pred)]+=1
print(json.dumps({"cases":len(rows),"first_turn_intent_accuracy":correct/len(rows),"confusion":{f"{a} -> {b}":n for (a,b),n in counts.items()},"note":"Offline baseline only; not live TMS success."},ensure_ascii=False,indent=2))
