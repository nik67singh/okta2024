import { Button } from "@/components/ui/button";
import { Save, Trash2, X, Lightbulb } from "lucide-react";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";

interface ConfigSidebarHeaderProps {
  agentId: string | null;
  onSave: () => void;
  onReset: (agentId: string) => void;
  showProTip: boolean;
  onCloseProTip: () => void;
}

export function ConfigSidebarHeader(props: ConfigSidebarHeaderProps) {
  const { agentId, onSave, onReset, showProTip, onCloseProTip } = props;

  return (
    <>
      <div className="flex flex-shrink-0 items-center justify-between border-b border-gray-200 p-4">
        <h2 className="text-lg font-semibold">Agent Configuration</h2>
        <div className="flex gap-2">
          <TooltipProvider>
            <Tooltip delayDuration={200}>
              <TooltipTrigger asChild>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    if (!agentId) return;
                    onReset(agentId);
                  }}
                >
                  <Trash2 className="mr-1 h-4 w-4" />
                  Reset
                </Button>
              </TooltipTrigger>
              <TooltipContent>
                <p>Reset the configuration to the last saved state</p>
              </TooltipContent>
            </Tooltip>

            <Tooltip delayDuration={200}>
              <TooltipTrigger asChild>
                <Button
                  size="sm"
                  onClick={onSave}
                >
                  <Save className="mr-1 h-4 w-4" />
                  Save
                </Button>
              </TooltipTrigger>
              <TooltipContent>
                <p>Save your changes to the agent</p>
              </TooltipContent>
            </Tooltip>
          </TooltipProvider>
        </div>
      </div>
      {showProTip && (
        <div className="p-4">
          <Alert variant="info">
            <Lightbulb className="size-4" />
            <AlertTitle>
              Pro Tip
              <Button
                size="icon"
                variant="ghost"
                className="absolute top-1 right-2 hover:bg-transparent"
                onClick={onCloseProTip}
              >
                <X className="size-4" />
              </Button>
            </AlertTitle>
            <AlertDescription>
              Changes made to the configuration will be saved automatically, but
              will only persist across sessions if you click "Save".
            </AlertDescription>
          </Alert>
        </div>
      )}
    </>
  );
}
