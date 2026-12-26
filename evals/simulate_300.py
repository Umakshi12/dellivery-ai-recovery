"""Local multi-turn simulation of all gold conversations. Does not call live TMS."""
import os,sys,json,zipfile,asyncio,tempfile
from pathlib import Path
os.environ.setdefault("BUSINESS_DATE","2026-12-14")
os.environ["DATABASE_PATH"]=tempfile.mktemp(suffix=".db")
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import store
from app.main import respond,clients,run_reminders
from app.tms import TMSClient

async def main(pack):
    with zipfile.ZipFile(pack) as z:
        cases=[json.loads(x) for x in z.read("sample_conversations.jsonl").decode().splitlines() if x.strip()]
    results=[]
    for i,case in enumerate(cases):
        awb=f"LOCAL-EVAL-{i:04d}"
        ndr={"ndr_id":case["conversation_id"],"awb":awb,"brand":case["brand"],"reason_code":case["reason_code"],"customer":{"phone":f"900000{i:04d}","preferred_language":case["language"]}}
        cid=store.create_conversation(awb,ndr,case["language"]); clients[cid]=TMSClient()
        for turn in case["customer_turns"]:
            await respond(cid,turn)
        if case["gold"]["action"]=="no_reply":
            with store.conn() as db: db.execute("UPDATE conversations SET created_at='2020-01-01T00:00:00+00:00' WHERE id=?",(cid,))
            await run_reminders(); await run_reminders()
        row=store.get_conversation(cid); ctx=store.get_context(row)
        with store.conn() as db:
            ops=[dict(x) for x in db.execute("SELECT action,status FROM operations WHERE awb=?",(awb,))]
        actions=[x["action"] for x in ops if x["status"]=="succeeded"]
        gold=case["gold"]["action"]
        expected={"reattempt":"reattempt","address_update":"address","prepaid":"prepaid","rto":"rto"}.get(gold)
        if expected: passed=expected in actions
        elif gold=="opt_out": passed=row["status"]=="opted_out"
        elif gold=="close_politely": passed=row["status"]=="closed"
        elif gold=="no_reply": passed=bool(ctx.get("reminder_sent")) and row["status"]=="human_review"
        else: passed=True
        results.append({"id":case["conversation_id"],"gold":gold,"actions":actions,"status":row["status"],"passed":bool(passed)})
    total=len(results); passed=sum(x["passed"] for x in results)
    summary={"cases":total,"local_state_machine_passed":passed,"pass_rate":passed/total,"live_tms_verified":False}
    print(json.dumps(summary,indent=2))
    Path("evals/simulation_report.json").write_text(json.dumps({"summary":summary,"cases":results},indent=2))

if __name__=="__main__":
    asyncio.run(main(sys.argv[1]))
