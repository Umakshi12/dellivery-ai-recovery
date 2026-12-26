# Evaluation

Run `pytest -q` for local tests. Run `python evals/run_eval.py /path/to/dellivery_pack_v1.1.zip` for first-turn intent classification and `python evals/simulate_300.py /path/to/dellivery_pack_v1.1.zip` for local multi-turn simulation.

The supplied 300 conversations are gold-labelled. The local state-machine simulation checks expected behavior using the demo TMS adapter; it does not prove live sandbox writes. For live acceptance, provision a tenant key, configure exact sandbox endpoint paths/payloads, and play each transcript through the required evaluation endpoints. Verify the resulting TMS state, including duplicate writes and lost-response behavior.

Report dimensions: outcome accuracy, structured field accuracy, language/script match, write-back accuracy, duplicate reattempt count (must be zero), STOP suppression, one-reminder limit, and cost per verified rescue.
