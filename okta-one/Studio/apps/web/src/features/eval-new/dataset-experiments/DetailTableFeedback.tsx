import { Box, Button, CircularProgress } from "@okta/odyssey-react-mui";
import {
  ChevronLeftIcon,
  ChevronRightIcon,
} from "@okta/odyssey-react-mui/icons";
import { experimentStyles } from "./datasets.styles";
import { detailText as t } from "./detail-utils";

export function DetailMissingValue() {
  return (
    <Box
      component="span"
      sx={experimentStyles.missingValue}
    >
      {t("missing")}
    </Box>
  );
}

export function DetailLoading() {
  return (
    <Box
      role="status"
      sx={experimentStyles.loading}
    >
      <CircularProgress ariaLabel={t("loading")} />
    </Box>
  );
}

export function DetailPagination({
  page,
  onPageChange,
  busy,
  hasNext,
}: {
  page: number;
  onPageChange: (page: number) => void;
  busy: boolean;
  hasNext: boolean;
}) {
  return (
    <Box sx={experimentStyles.pagination}>
      <Button
        variant="tertiary"
        ariaLabel={t("previous")}
        startIcon={<ChevronLeftIcon />}
        isDisabled={busy || page === 0}
        onClick={() => onPageChange(page - 1)}
      />
      <span role="status">{t("page", { page: page + 1 })}</span>
      <Button
        variant="tertiary"
        ariaLabel={t("next")}
        startIcon={<ChevronRightIcon />}
        isDisabled={busy || !hasNext}
        onClick={() => onPageChange(page + 1)}
      />
    </Box>
  );
}
