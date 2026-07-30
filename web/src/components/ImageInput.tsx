'use client';

import React, {
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
} from 'react';
import { fetchThumbnailFromLink } from '../lib/api';

type SourceMode = 'upload' | 'link';

interface ImageInputProps {
  label: string;
  onImageChange: (file: File | null) => void;
  selectedFile?: File | null;
  disabled?: boolean;
}

const ACCEPTED_TYPES = 'image/jpeg,image/png,image/webp';
const MAX_BYTES = 3_000_000;

export function ImageInput({
  label,
  onImageChange,
  selectedFile,
  disabled,
}: ImageInputProps) {
  const inputId = useId();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const currentFileRef = useRef<File | null>(null);
  const [mode, setMode] = useState<SourceMode>('upload');
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [link, setLink] = useState('');
  const [linkLoading, setLinkLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const updatePreview = useCallback((file: File | null) => {
    setPreviewUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return file ? URL.createObjectURL(file) : null;
    });
  }, []);

  const setImage = (file: File | null) => {
    currentFileRef.current = file;
    updatePreview(file);
    onImageChange(file);
  };

  useEffect(() => {
    if (
      selectedFile !== undefined &&
      selectedFile !== currentFileRef.current
    ) {
      currentFileRef.current = selectedFile;
      updatePreview(selectedFile);
    }
  }, [selectedFile, updatePreview]);

  useEffect(
    () => () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    },
    [previewUrl],
  );

  const handleFile = (file: File | null) => {
    setError(null);
    if (!file) {
      setImage(null);
      return;
    }
    if (!ACCEPTED_TYPES.split(',').includes(file.type)) {
      setError('Use a JPEG, PNG, or WebP image.');
      setImage(null);
      return;
    }
    if (file.size > MAX_BYTES) {
      setError('Image is larger than 3 MB. Export a smaller version and try again.');
      setImage(null);
      return;
    }
    setImage(file);
  };

  const handleLinkFetch = async () => {
    if (!link.trim()) return;
    setError(null);
    setLinkLoading(true);
    try {
      const file = await fetchThumbnailFromLink(link.trim());
      setImage(file);
    } catch (err) {
      setImage(null);
      setError(err instanceof Error ? err.message : 'Could not fetch that link.');
    } finally {
      setLinkLoading(false);
    }
  };

  const switchMode = (next: SourceMode) => {
    setMode(next);
    setError(null);
  };

  return (
    <div className="field">
      <label htmlFor={inputId}>{label}</label>

      <div className="segmented" role="group" aria-label={`${label}: choose image source`} style={{ marginBottom: '12px' }}>
        <button type="button" aria-pressed={mode === 'upload'} onClick={() => switchMode('upload')} disabled={disabled}>
          Upload file
        </button>
        <button type="button" aria-pressed={mode === 'link'} onClick={() => switchMode('link')} disabled={disabled}>
          Paste a link
        </button>
      </div>

      {mode === 'upload' ? (
        <>
          <input
            ref={fileInputRef}
            id={inputId}
            type="file"
            accept={ACCEPTED_TYPES}
            className="visually-hidden"
            onChange={(e) => handleFile(e.target.files?.[0] ?? null)}
            disabled={disabled}
            aria-describedby={error ? `${inputId}-error` : undefined}
          />
          <button
            type="button"
            className="dropzone"
            onClick={() => fileInputRef.current?.click()}
            disabled={disabled}
          >
            {previewUrl
              ? 'Choose a different image'
              : 'Click to choose an image: JPEG, PNG, or WebP, up to 3 MB'}
          </button>
        </>
      ) : (
        <div style={{ display: 'flex', gap: '8px' }}>
          <input
            id={inputId}
            type="url"
            placeholder="YouTube video link, video ID, or i.ytimg.com image link"
            value={link}
            onChange={(e) => setLink(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault();
                handleLinkFetch();
              }
            }}
            disabled={disabled || linkLoading}
            aria-describedby={error ? `${inputId}-error` : undefined}
          />
          <button
            type="button"
            className="btn btn-secondary"
            onClick={handleLinkFetch}
            disabled={disabled || linkLoading || !link.trim()}
          >
            {linkLoading ? 'Fetching…' : 'Fetch'}
          </button>
        </div>
      )}

      {error && (
        <span id={`${inputId}-error`} className="form-error" role="alert">
          {error}
        </span>
      )}

      {previewUrl && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={previewUrl} alt={`${label} preview`} className="thumb-preview" style={{ marginTop: '12px' }} />
      )}
    </div>
  );
}
