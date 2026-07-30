import { NextRequest, NextResponse } from 'next/server';
import crypto from 'crypto';
import ipaddr from 'ipaddr.js';

function normalizeIp(ip: string): string {
  try {
    let parsed = ipaddr.parse(ip);
    if (parsed.kind() === 'ipv6') {
      const ipv6 = parsed as ipaddr.IPv6;
      if (ipv6.isIPv4MappedAddress()) {
        parsed = ipv6.toIPv4Address();
      }
    }
    if (parsed.kind() === 'ipv6') {
      const parts = (parsed as ipaddr.IPv6).parts;
      return `${parts[0].toString(16)}:${parts[1].toString(16)}:${parts[2].toString(16)}:${parts[3].toString(16)}::/64`;
    }
    return parsed.toString();
  } catch (err) {
    return '127.0.0.1';
  }
}

async function handleProxy(req: NextRequest) {
  try {
    const spaceUrl = process.env.SPACE_URL || 'http://localhost:8000';
    const sharedSecret = process.env.SPACE_SHARED_SECRET || 'dev_secret';

    const targetPath = req.nextUrl.searchParams.get('path');
    if (!targetPath) {
      return NextResponse.json({ error: 'Missing path parameter' }, { status: 400 });
    }

    const forwardedFor = req.headers.get('x-forwarded-for');
    const rawIp = forwardedFor
      ? forwardedFor.split(',')[0].trim()
      : (req.headers.get('x-real-ip') || '127.0.0.1');
    const normalizedIp = normalizeIp(rawIp);
    const clientHash = crypto.createHash('sha256').update(normalizedIp).digest('hex');

    const contentLength = parseInt(req.headers.get('content-length') || '0', 10);
    // Three 3 MB candidate images plus multipart framing must fit through the
    // same-origin proxy. The FastAPI service still enforces 8 MB per image.
    if (contentLength > 25 * 1024 * 1024) {
      return NextResponse.json({ error: 'Payload too large' }, { status: 413 });
    }

    const bodyBuffer = await req.arrayBuffer();
    const contentSha256 = crypto.createHash('sha256').update(Buffer.from(bodyBuffer)).digest('hex');
    
    const timestamp = (Date.now() / 1000).toString();
    const nonce = crypto.randomBytes(16).toString('hex');
    
    const method = req.method;
    const canonicalString = `${method}\n${targetPath}\n${timestamp}\n${nonce}\n${contentSha256}\n${clientHash}`;
    
    const signature = crypto.createHmac('sha256', sharedSecret)
      .update(canonicalString)
      .digest('hex');

    const reqId = req.headers.get('x-request-id') || crypto.randomUUID();

    const headers = new Headers();
    headers.set('X-TS-Timestamp', timestamp);
    headers.set('X-TS-Nonce', nonce);
    headers.set('X-TS-Content-SHA256', contentSha256);
    headers.set('X-TS-Client-Hash', clientHash);
    headers.set('X-TS-Signature', signature);
    headers.set('X-Request-Id', reqId);
    
    const contentType = req.headers.get('content-type');
    if (contentType) {
      headers.set('Content-Type', contentType);
    }

    const fetchOptions: RequestInit = {
      method,
      headers,
    };
    if (method !== 'GET' && method !== 'HEAD') {
      fetchOptions.body = bodyBuffer;
    }

    const spaceRes = await fetch(`${spaceUrl}${targetPath}`, fetchOptions);

    const responseBody = await spaceRes.arrayBuffer();
    const resHeaders = new Headers(spaceRes.headers);
    
    return new NextResponse(responseBody, {
      status: spaceRes.status,
      headers: resHeaders,
    });
    
  } catch (err: unknown) {
    console.error('Proxy error:', err);
    return NextResponse.json({ error: 'Internal Server Error' }, { status: 500 });
  }
}

export async function GET(req: NextRequest) {
  return handleProxy(req);
}

export async function POST(req: NextRequest) {
  return handleProxy(req);
}
