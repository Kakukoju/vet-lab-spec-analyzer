interface EmptyStateProps {
  /** Primary message */
  message: string;
  /** Optional additional description */
  description?: string;
  /** Optional action button */
  action?: {
    label: string;
    onClick: () => void;
  };
}

/**
 * Displays an empty state message when no data is available.
 */
export function EmptyState({ message, description, action }: EmptyStateProps) {
  return (
    <div
      className="skyla-empty-state"
      role="status"
    >
      <span aria-hidden="true" style={{ fontSize: '2.5rem', display: 'block', marginBottom: '1rem', opacity: 0.6 }}>
        📋
      </span>
      <h3>{message}</h3>
      {description && <p>{description}</p>}
      {action && (
        <button
          onClick={action.onClick}
          className="skyla-btn skyla-btn-primary"
        >
          {action.label}
        </button>
      )}
    </div>
  );
}

export default EmptyState;
