// GET/POST /api/check on mor-seal.pages.dev: the verdict of `mor check-explorer`, from an always-on server.
// Logic and documentation: functions/_lib/check.js.
import { handle } from "../_lib/check.js";

export const onRequest = (context) => handle(context.request);
