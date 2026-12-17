import "server-only";

import createClient from "openapi-fetch";

import { serverApiUrl } from "../config/env";
import type { paths } from "./schema";

/** The API client for server components: public data only (no user session on the server). */
export const serverApi = createClient<paths>({ baseUrl: serverApiUrl() });
