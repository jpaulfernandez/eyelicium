'use client';

import React, {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
} from 'react';
import type {
  AttentionScoreResponse,
  V5AnalysisResponse,
  V5ChannelContext,
} from '../../lib/api';

export interface ThumbnailReportSession {
  file: File;
  title: string;
  category: string;
  result: V5AnalysisResponse;
  attentionResult: AttentionScoreResponse | null;
  attentionError: string | null;
  requestedChannel: string;
  channelContext: V5ChannelContext | null;
  channelError: string | null;
}

interface ReportContextValue {
  session: ThumbnailReportSession | null;
  setSession: (session: ThumbnailReportSession) => void;
  updateSession: (updates: Partial<ThumbnailReportSession>) => void;
  clearSession: () => void;
}

const ReportContext = createContext<ReportContextValue | null>(null);

export function ReportProvider({ children }: { children: React.ReactNode }) {
  const [session, setSessionState] = useState<ThumbnailReportSession | null>(null);

  const updateSession = useCallback((updates: Partial<ThumbnailReportSession>) => {
    setSessionState((current) => (current ? { ...current, ...updates } : current));
  }, []);
  const clearSession = useCallback(() => setSessionState(null), []);
  const value = useMemo(
    () => ({
      session,
      setSession: setSessionState,
      updateSession,
      clearSession,
    }),
    [clearSession, session, updateSession],
  );

  return (
    <ReportContext.Provider value={value}>
      {children}
    </ReportContext.Provider>
  );
}

export function useReportSession() {
  const context = useContext(ReportContext);
  if (!context) {
    throw new Error('useReportSession must be used inside ReportProvider');
  }
  return context;
}
