const BLOB_ENVIRONMENT_KEYS = new Set([
  'BLOB_READ_WRITE_TOKEN',
  'BLOB_STORE_ID',
  'VERCEL_OIDC_TOKEN',
]);

/**
 * Prefer Vercel's short-lived OIDC credentials whenever a connected Blob store
 * supplies BLOB_STORE_ID. A read-write token remains available for local and
 * legacy deployments that have not been upgraded yet.
 *
 * @param {NodeJS.ProcessEnv | Record<string, string | undefined>} environment
 * @returns {
 *   | { mode: 'oidc'; options: { storeId: string } }
 *   | { mode: 'read-write-token'; options: { token: string } }
 *   | null
 * }
 */
export function resolveBlobAuth(environment = process.env) {
  const storeId = environment.BLOB_STORE_ID?.trim();
  if (storeId) {
    return {
      mode: 'oidc',
      options: { storeId },
    };
  }

  const token = environment.BLOB_READ_WRITE_TOKEN?.trim();
  if (token) {
    return {
      mode: 'read-write-token',
      options: { token },
    };
  }

  return null;
}

/**
 * Parse only the Blob-related entries needed by the standalone export script.
 * Existing process environment values always take precedence over .env.local.
 *
 * @param {string} contents
 * @returns {Record<string, string>}
 */
export function parseBlobEnvironment(contents) {
  /** @type {Record<string, string>} */
  const values = {};

  for (const line of contents.split(/\r?\n/)) {
    const match = line.match(
      /^\s*(?:export\s+)?([A-Z][A-Z0-9_]*)\s*=\s*(.*?)\s*$/,
    );
    if (!match || !BLOB_ENVIRONMENT_KEYS.has(match[1])) continue;

    let value = match[2];
    const quote = value[0];
    if ((quote === '"' || quote === "'") && value.endsWith(quote)) {
      value = value.slice(1, -1);
    } else {
      value = value.replace(/\s+#.*$/, '').trim();
    }

    if (value) values[match[1]] = value;
  }

  return values;
}

/**
 * @param {string} contents
 * @param {NodeJS.ProcessEnv | Record<string, string | undefined>} environment
 */
export function applyBlobEnvironment(contents, environment = process.env) {
  const values = parseBlobEnvironment(contents);
  for (const [key, value] of Object.entries(values)) {
    if (!environment[key]) environment[key] = value;
  }
}
