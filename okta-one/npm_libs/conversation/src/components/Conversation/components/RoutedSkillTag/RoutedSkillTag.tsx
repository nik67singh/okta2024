import { FC } from "react";
import { Tooltip } from "@mui/material";
import { Box } from "@okta/odyssey-react-mui";
import { AppsSelectedIcon } from "@okta/odyssey-react-mui/icons";
import { styles } from "./RoutedSkillTag.styles";
import { formatRoutedSkillLabel } from "./RoutedSkillTag.utils";

export namespace RoutedSkillTag {
  export interface Props {
    skillNames: string[];
  }
}

export const RoutedSkillTag: FC<RoutedSkillTag.Props> = ({ skillNames }) => {
  const label = formatRoutedSkillLabel(skillNames);
  const pill = (
    <span
      aria-label={skillNames.join(", ")}
      className="routed-skill-tooltip-trigger"
      tabIndex={0}
    >
      <Box component="span" sx={styles.pill}>
        <Box sx={styles.icon}>
          <AppsSelectedIcon aria-hidden="true" />
        </Box>
        <Box component="span" sx={styles.label}>
          {label}
        </Box>
      </Box>
    </span>
  );

  return (
    <Box sx={styles.root}>
      <Box component="span" sx={styles.caption}>
        Routed coworker skill
      </Box>
      <Tooltip
        describeChild
        placement="top"
        slotProps={{ tooltip: { sx: styles.tooltip } }}
        title={
          skillNames.length > 1 ? (
            <Box sx={styles.tooltipList}>
              {skillNames.map((skillName, index) => (
                <Box component="span" key={`${skillName}-${index}`}>
                  {skillName}
                </Box>
              ))}
            </Box>
          ) : (
            skillNames[0]
          )
        }
      >
        {pill}
      </Tooltip>
    </Box>
  );
};
