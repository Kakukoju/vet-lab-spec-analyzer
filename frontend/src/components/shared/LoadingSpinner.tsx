interface LoadingSpinnerProps {
  /** Optional message to display below the spinner */
  message?: string;
  /** Size variant */
  size?: 'small' | 'medium' | 'large';
}

const sizeMap = {
  small: 24,
  medium: 40,
  large: 56,
};

/**
 * Displays an accessible loading spinner with optional message.
 */
export function LoadingSpinner({ message = 'Loading...', size = 'medium' }: LoadingSpinnerProps) {
  const px = sizeMap[size];

  return (
    <div
      className="skyla-spinner"
      role="status"
      aria-live="polite"
    >
      <svg
        width={px}
        height={px}
        viewBox="0 0 24 24"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
        style={{ animation: 'spin 1s linear infinite' }}
      >
        <circle
          cx="12"
          cy="12"
          r="10"
          stroke="currentColor"
          strokeWidth="3"
          fill="none"
          opacity="0.25"
        />
        <path
          d="M12 2a10 10 0 0 1 10 10"
          stroke="currentColor"
          strokeWidth="3"
          fill="none"
          strokeLinecap="round"
        />
      </svg>
      {message && <span style={{ fontSize: '0.875rem' }}>{message}</span>}
    </div>
  );
}

export default LoadingSpinner;
