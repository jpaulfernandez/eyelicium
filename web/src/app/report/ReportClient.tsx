'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import React, {
  useCallback,
  useEffect,
  useState,
} from 'react';
import { ArrowLeft, ScanSearch } from 'lucide-react';
import { ScoreResult } from '../../components/v5/ScoreResult';
import { channelContextV5 } from '../../lib/api';
import { useReportSession } from './ReportContext';

export function ReportClient() {
  const router = useRouter();
  const { session, updateSession, clearSession } = useReportSession();
  const [channelPending, setChannelPending] = useState(false);
  const reportResult = session?.result;
  const sessionFile = session?.file;
  const sessionTitle = session?.title;
  const sessionCategory = session?.category;
  const requestedChannel = session?.requestedChannel.trim() ?? '';
  const currentChannelContext = session?.channelContext;
  const currentChannelError = session?.channelError;
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);

  useEffect(() => {
    if (!sessionFile) {
      setPreviewUrl(null);
      return;
    }
    const objectUrl = URL.createObjectURL(sessionFile);
    setPreviewUrl(objectUrl);
    return () => URL.revokeObjectURL(objectUrl);
  }, [sessionFile]);

  const loadChannel = useCallback(async (channel: string) => {
    if (!sessionFile || sessionTitle === undefined || !sessionCategory || channelPending) {
      return;
    }
    setChannelPending(true);
    updateSession({ requestedChannel: channel, channelError: null });
    try {
      const channelContext = await channelContextV5({
        image: sessionFile,
        title: sessionTitle,
        category: sessionCategory,
        channel,
      });
      updateSession({ channelContext, channelError: null });
    } catch (cause) {
      updateSession({
        channelContext: null,
        channelError:
          cause instanceof Error
            ? cause.message
            : 'We could not compare that channel right now.',
      });
    } finally {
      setChannelPending(false);
    }
  }, [
    channelPending,
    sessionCategory,
    sessionFile,
    sessionTitle,
    updateSession,
  ]);

  useEffect(() => {
    if (!reportResult || !previewUrl) return;
    const frame = window.requestAnimationFrame(() => {
      document.getElementById('attention-readiness-title')?.focus({
        preventScroll: true,
      });
      window.scrollTo({ top: 0, behavior: 'auto' });
    });
    return () => window.cancelAnimationFrame(frame);
  }, [previewUrl, reportResult]);

  useEffect(() => {
    if (
      !previewUrl ||
      !requestedChannel ||
      currentChannelContext ||
      currentChannelError ||
      channelPending
    ) {
      return;
    }
    void loadChannel(requestedChannel);
  }, [
    channelPending,
    loadChannel,
    currentChannelContext,
    currentChannelError,
    previewUrl,
    requestedChannel,
  ]);

  if (!session) {
    return (
      <section className="report-empty" aria-labelledby="report-empty-title">
        <ScanSearch aria-hidden="true" size={30} />
        <h1 id="report-empty-title">Your report will appear here</h1>
        <p>Test a thumbnail first, then we will bring you straight to this page.</p>
        <Link className="btn btn-primary" href="/">
          Test a thumbnail
        </Link>
      </section>
    );
  }

  if (!previewUrl) {
    return (
      <section
        className="report-empty"
        aria-labelledby="report-preview-title"
        role="status"
      >
        <ScanSearch aria-hidden="true" size={30} />
        <h1 id="report-preview-title">Preparing your visual report</h1>
        <p>Setting up the feed preview and channel comparison image.</p>
      </section>
    );
  }

  const reset = () => {
    clearSession();
    router.push('/');
  };

  return (
    <div className="creator-report-page">
      <button className="report-back" type="button" onClick={reset}>
        <ArrowLeft aria-hidden="true" size={16} />
        Test another thumbnail
      </button>
      <ScoreResult
        result={session.result}
        previewUrl={previewUrl}
        channelContext={session.channelContext}
        onLoadChannel={loadChannel}
        initialChannel={session.requestedChannel}
        channelPending={channelPending}
        channelError={session.channelError}
        attentionResult={session.attentionResult}
        attentionError={session.attentionError}
        title={session.title}
        category={session.category}
      />
    </div>
  );
}
