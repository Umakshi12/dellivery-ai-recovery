# Dellivery AI Recovery Frontend

Dedicated frontend boundary for customer chat and the operations dashboard. The UI calls authenticated backend APIs only.

Rules:
- No database access, TMS credentials or direct TMS calls in the browser.
- No shipment decision or authorization logic in UI code.
- Customer chat and operator console remain separate application areas.

The current pilot still serves legacy HTML from FastAPI. This folder is the new frontend foundation and does not yet replace those screens.
