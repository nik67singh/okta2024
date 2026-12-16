import { Box } from "@okta/odyssey-react-mui";
import { dottedSpinnerStyles as styles } from "../DottedSpinner.styles";

/** Decorative: the surrounding status or progress text supplies its accessible label. */
export function DottedSpinner() {
  return (
    <span
      aria-hidden="true"
      role="progressbar"
    >
      <Box
        component="span"
        sx={styles.root}
      >
        {Array.from({ length: 8 }, (_, index) => (
          <Box
            component="span"
            key={index}
            sx={{
              ...styles.dot,
              transform: `rotate(${index * 45}deg) translateY(-8px)`,
              animationDelay: `${-1 + index / 8}s`,
              opacity: 1 - index * 0.1,
            }}
          />
        ))}
      </Box>
    </span>
  );
}
