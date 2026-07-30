import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import test from 'node:test';

import { put } from '@vercel/blob';

import {
  applyBlobEnvironment,
  parseBlobEnvironment,
  resolveBlobAuth,
} from '../../src/lib/blob-auth.mjs';

test('OIDC store configuration takes precedence over a legacy token', () => {
  assert.deepEqual(
    resolveBlobAuth({
      BLOB_STORE_ID: ' store_abc123 ',
      BLOB_READ_WRITE_TOKEN: 'legacy-token',
    }),
    {
      mode: 'oidc',
      options: { storeId: 'store_abc123' },
    },
  );
});

test('legacy read-write token remains a supported fallback', () => {
  assert.deepEqual(
    resolveBlobAuth({ BLOB_READ_WRITE_TOKEN: ' legacy-token ' }),
    {
      mode: 'read-write-token',
      options: { token: 'legacy-token' },
    },
  );
});

test('missing and blank credentials keep the study browser-only', () => {
  assert.equal(resolveBlobAuth({}), null);
  assert.equal(
    resolveBlobAuth({
      BLOB_STORE_ID: ' ',
      BLOB_READ_WRITE_TOKEN: '',
    }),
    null,
  );
});

test('local Blob environment parsing ignores unrelated values', () => {
  assert.deepEqual(
    parseBlobEnvironment(`
      BLOB_STORE_ID="store_abc123"
      VERCEL_OIDC_TOKEN='header.payload.signature'
      BLOB_READ_WRITE_TOKEN=legacy-token # fallback
      OTHER_SECRET=do-not-load
    `),
    {
      BLOB_STORE_ID: 'store_abc123',
      VERCEL_OIDC_TOKEN: 'header.payload.signature',
      BLOB_READ_WRITE_TOKEN: 'legacy-token',
    },
  );
});

test('local environment values never overwrite explicit process values', () => {
  const environment = {
    BLOB_STORE_ID: 'store_from_process',
  };

  applyBlobEnvironment(
    'BLOB_STORE_ID=store_from_file\nBLOB_READ_WRITE_TOKEN=file-token',
    environment,
  );

  assert.deepEqual(environment, {
    BLOB_STORE_ID: 'store_from_process',
    BLOB_READ_WRITE_TOKEN: 'file-token',
  });
});

test('the Blob SDK uses the resolved OIDC token and connected store ID', async (t) => {
  let observedHeaders;
  const server = createServer(async (request, response) => {
    for await (const _chunk of request) {
      // Consume the upload body before returning the fake Blob response.
    }
    observedHeaders = request.headers;
    response.writeHead(200, { 'Content-Type': 'application/json' });
    response.end(
      JSON.stringify({
        url: 'https://test123.private.blob.vercel-storage.com/test.json',
        downloadUrl:
          'https://test123.private.blob.vercel-storage.com/test.json?download=1',
        pathname: 'test.json',
        contentType: 'application/json',
        contentDisposition: 'inline; filename="test.json"',
        etag: '"test-etag"',
      }),
    );
  });

  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const address = server.address();
  assert.ok(address && typeof address === 'object');

  const environmentKeys = [
    'BLOB_READ_WRITE_TOKEN',
    'VERCEL_BLOB_API_URL',
    'VERCEL_OIDC_TOKEN',
  ];
  const previousEnvironment = Object.fromEntries(
    environmentKeys.map((key) => [key, process.env[key]]),
  );
  const encodedHeader = Buffer.from(
    JSON.stringify({ alg: 'none', typ: 'JWT' }),
  ).toString('base64url');
  const encodedPayload = Buffer.from(
    JSON.stringify({ exp: Math.floor(Date.now() / 1000) + 3600 }),
  ).toString('base64url');
  const oidcToken = `${encodedHeader}.${encodedPayload}.test-signature`;

  process.env.VERCEL_BLOB_API_URL = `http://127.0.0.1:${address.port}`;
  process.env.VERCEL_OIDC_TOKEN = oidcToken;
  delete process.env.BLOB_READ_WRITE_TOKEN;

  t.after(async () => {
    for (const [key, value] of Object.entries(previousEnvironment)) {
      if (value === undefined) delete process.env[key];
      else process.env[key] = value;
    }
    await new Promise((resolve, reject) => {
      server.close((error) => {
        if (error) reject(error);
        else resolve();
      });
    });
  });

  const auth = resolveBlobAuth({ BLOB_STORE_ID: 'store_test123' });
  assert.equal(auth?.mode, 'oidc');

  await put('test.json', '{}', {
    access: 'private',
    addRandomSuffix: false,
    contentType: 'application/json',
    ...auth?.options,
  });

  assert.equal(observedHeaders?.authorization, `Bearer ${oidcToken}`);
  assert.equal(observedHeaders?.['x-vercel-blob-store-id'], 'test123');
});
