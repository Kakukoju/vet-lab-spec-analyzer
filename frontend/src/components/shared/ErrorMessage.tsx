interface ErrorMessageProps {
  /** The error message to display */
  message: string;
  /** Optional title for the error */
  title?: string;
  /** Optional retry callback */
  onRetry?: () => void;
}

/**
 * Displays an error message with optional retry button.
 */
export function ErrorMessage({
  message,
  title = 'Error',
  onRetry,
}: ErrorMessageProps) {
  return (
    <div
      className="skyla-alert-error"
      role="alert"
    >
      <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.75rem' }}>
        <span aria-hidden="true" style={{ fontSize: '1.25rem', lineHeight: 1 }}>⚠️</span>
        <div style={{ flex: 1 }}>
          <h3 style={{ margin: '0 0 0.25rem 0', fontSize: '0.875rem', fontWeight: 600 }}>
            {title}
          </h3>
          <p style={{ margin: 0, fontSize: '0.875rem' }}>{message}</p>
        </div>
      </div>
      {onRetry && (
        <button
          onClick={onRetry}
          className="skyla-btn skyla-btn-danger"
          style={{ marginTop: '0.75rem' }}
        >
          Retry
        </button>
      )}
    </div>
  );
}

export default ErrorMessage;
