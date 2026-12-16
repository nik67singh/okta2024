import { useState } from "react";
import { Box, Heading3, MenuItem, Subordinate } from "@okta/odyssey-react-mui";
import { UserProfileMenuButton } from "@okta/odyssey-react-mui/labs";
import { toast } from "@/components/ui/toast";

import type { AssumedRole } from "@/lib/capabilities";
import type { useAuthContext } from "@/providers/Auth";
import { useCapabilityContext } from "@/providers/Capability";
import { ProfileAvatar } from "../atoms/ProfileAvatar";
import { getInitials } from "../profile-utils";
import { sidebarLayoutStyles } from "../index.styles";
import { sidebarTranslations } from "../translations";
import { AssumeRoleDialog } from "./AssumeRoleDialog";
type AuthContextValue = ReturnType<typeof useAuthContext>;

type StudioUserFooterProps = {
  isAuthenticated: AuthContextValue["isAuthenticated"];
  /** Avatar only, for the collapsed nav rail. */
  isCompact?: boolean;
  signIn: AuthContextValue["signIn"];
  signOut: AuthContextValue["signOut"];
  user: AuthContextValue["user"];
};

export function StudioUserFooter({
  isAuthenticated,
  isCompact = false,
  signIn,
  signOut,
  user,
}: StudioUserFooterProps) {
  const [isSigningOut, setIsSigningOut] = useState(false);
  const [isAssumeDialogOpen, setIsAssumeDialogOpen] = useState(false);
  const [isChangingRole, setIsChangingRole] = useState(false);
  const {
    access,
    assumeRole,
    error,
    isLoading,
    revertRole,
    switchToBuilderView,
    switchToReviewerView,
  } = useCapabilityContext();
  let roleLabel = "";
  if (isAuthenticated && access && !isLoading && !error) {
    if (access.assumption) {
      roleLabel = sidebarTranslations.account.actingAs(
        sidebarTranslations.account.assumedRoleLabel(access.assumption.role),
      );
    } else if (access.canSwitchReviewerView) {
      roleLabel =
        access.activeView === "reviewer"
          ? sidebarTranslations.account.reviewer()
          : sidebarTranslations.account.builder();
    } else if (access.isSuperAdmin) {
      roleLabel = sidebarTranslations.account.superAdmin();
    } else if (
      Object.values(access.ownership).some((ids) => (ids?.length ?? 0) > 0)
    ) {
      roleLabel = sidebarTranslations.account.owner();
    } else if (access.isReviewer) {
      roleLabel = sidebarTranslations.account.reviewer();
    }
  }
  const rawDisplayName = user?.displayName?.trim();
  const displayName =
    rawDisplayName ||
    user?.email?.split("@")[0] ||
    sidebarTranslations.account.defaultDisplayName();
  const userName = user?.email || sidebarTranslations.account.defaultUserName();
  const orgName = user?.companyName || "";
  const profileInitials = getInitials(displayName);

  const handleAuthAction = async () => {
    if (isSigningOut) return;

    if (!isAuthenticated) {
      await signIn();
      return;
    }

    setIsSigningOut(true);
    try {
      await signOut();
    } finally {
      setIsSigningOut(false);
    }
  };

  const handleAssumeRole = async (role: AssumedRole) => {
    if (!assumeRole) return;
    setIsChangingRole(true);
    try {
      await assumeRole(role);
      setIsAssumeDialogOpen(false);
      toast.success(sidebarTranslations.account.assumeRoleSuccess(), {
        richColors: true,
      });
    } catch {
      toast.error(sidebarTranslations.account.assumeRoleError(), {
        richColors: true,
      });
    } finally {
      setIsChangingRole(false);
    }
  };

  const handleRevertRole = async () => {
    if (!revertRole || isChangingRole) return;
    setIsChangingRole(true);
    try {
      await revertRole();
      toast.success(sidebarTranslations.account.revertRoleSuccess(), {
        richColors: true,
      });
    } catch {
      toast.error(sidebarTranslations.account.revertRoleError(), {
        richColors: true,
      });
    } finally {
      setIsChangingRole(false);
    }
  };

  const handleViewSwitch = async () => {
    const switchView =
      access?.activeView === "reviewer"
        ? switchToBuilderView
        : switchToReviewerView;
    if (!switchView || isChangingRole) return;
    setIsChangingRole(true);
    try {
      await switchView();
    } catch {
      toast.error(sidebarTranslations.account.switchViewError(), {
        richColors: true,
      });
    } finally {
      setIsChangingRole(false);
    }
  };

  return (
    <Box
      id="studio-side-nav-footer"
      sx={
        isCompact
          ? sidebarLayoutStyles.compactFooter
          : sidebarLayoutStyles.footer
      }
      testId="studio-side-nav-footer"
    >
      <UserProfileMenuButton
        ariaLabel={sidebarTranslations.account.menuAriaLabel(displayName)}
        menuAlignment="left"
        orgName={roleLabel}
        popoverContent={
          <Box
            id="studio-side-nav-user-popover"
            sx={sidebarLayoutStyles.popover}
            testId="studio-side-nav-user-popover"
          >
            <Box
              id="studio-side-nav-user-popover-header"
              sx={sidebarLayoutStyles.popoverHeader}
              testId="studio-side-nav-user-popover-header"
            >
              <Heading3>{displayName}</Heading3>
              <Subordinate>{userName}</Subordinate>
              <Subordinate>{orgName}</Subordinate>
            </Box>
            <Box
              id="studio-side-nav-user-popover-actions"
              aria-label="Account actions"
              role="menu"
              sx={sidebarLayoutStyles.popoverActions}
              testId="studio-side-nav-user-popover-actions"
            >
              {access?.canAssumeRole && !access.assumption ? (
                <MenuItem onClick={() => setIsAssumeDialogOpen(true)}>
                  {sidebarTranslations.account.assumeRoleMenuItem()}
                </MenuItem>
              ) : null}
              {access?.assumption ? (
                <MenuItem
                  isDisabled={isChangingRole}
                  onClick={() => void handleRevertRole()}
                >
                  {isChangingRole
                    ? sidebarTranslations.account.revertingRole()
                    : sidebarTranslations.account.revertRole()}
                </MenuItem>
              ) : null}
              {access?.canSwitchReviewerView ? (
                <MenuItem
                  isDisabled={isChangingRole}
                  onClick={() => void handleViewSwitch()}
                >
                  {isChangingRole
                    ? sidebarTranslations.account.switchingView()
                    : access.activeView === "reviewer"
                      ? sidebarTranslations.account.switchToBuilderView()
                      : sidebarTranslations.account.switchToReviewerView()}
                </MenuItem>
              ) : null}
              <MenuItem onClick={handleAuthAction}>
                {isAuthenticated
                  ? isSigningOut
                    ? sidebarTranslations.account.signingOut()
                    : sidebarTranslations.account.signOut()
                  : sidebarTranslations.account.signIn()}
              </MenuItem>
            </Box>
          </Box>
        }
        profileIcon={<ProfileAvatar initials={profileInitials} />}
        userName={displayName}
      />
      {isAssumeDialogOpen ? (
        <AssumeRoleDialog
          isSubmitting={isChangingRole}
          onAssume={handleAssumeRole}
          onClose={() => setIsAssumeDialogOpen(false)}
        />
      ) : null}
    </Box>
  );
}
