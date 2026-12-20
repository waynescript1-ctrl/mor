// GET /api/health on mor-seal.pages.dev: the Zcash testnet tip the explorer sees, and when it was mined.
import { handle } from "../_lib/check.js";

export const onRequest = (context) => handle(context.request);
