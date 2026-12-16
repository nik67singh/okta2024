import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";

interface RegisterToolDisabledDialogProps {
  open: boolean;
  onClose: () => void;
}

export function RegisterToolDisabledDialog({
  open,
  onClose,
}: RegisterToolDisabledDialogProps) {
  return (
    <AlertDialog
      open={open}
      onOpenChange={(isOpen) => {
        if (!isOpen) onClose();
      }}
    >
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>Tool registration disabled</AlertDialogTitle>
          <AlertDialogDescription>
            Self-registration for tools is currently disabled to protect routing
            accuracy.
            <br />
            <br />
            To register a new tool, please submit your request in{" "}
            <a
              href="https://okta.enterprise.slack.com/archives/C0BMJVBS9L2"
              target="_blank"
              rel="noreferrer"
              className="text-blue-600 underline"
            >
              #oktaonestudio-uat-tool-requests
            </a>
            , and the TDI Platform team will review and complete the
            registration on your behalf.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogAction onClick={onClose}>Close</AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
