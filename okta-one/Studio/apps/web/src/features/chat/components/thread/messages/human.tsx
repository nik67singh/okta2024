import { useStreamContext } from "@/features/chat/providers/FGAStream";
import { Message } from "@langchain/langgraph-sdk";
import { useState } from "react";
import { getContentString } from "@/features/chat/utils/content-string";
import { cn } from "@/lib/utils";
import { Textarea } from "@/components/ui/textarea";
import { BranchSwitcher, CommandBar } from "./shared";
import { useQueryState } from "nuqs";
import { useConfigStore } from "@/features/chat/hooks/use-config-store";
import { MultimodalPreview } from "./MultimodalPreview";
import { isBase64ContentBlock } from "@/lib/multimodal-utils";

type StreamContext = ReturnType<typeof useStreamContext>;
type MessageMetadata = ReturnType<StreamContext["getMessagesMetadata"]>;

function EditableContent({
  value,
  setValue,
  onSubmit,
}: {
  value: string;
  setValue: React.Dispatch<React.SetStateAction<string>>;
  onSubmit: () => void;
}) {
  const handleKeyDown = (e: React.KeyboardEvent) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
      e.preventDefault();
      onSubmit();
    }
  };

  return (
    <Textarea
      value={value}
      onChange={(e) => setValue(e.target.value)}
      onKeyDown={handleKeyDown}
      className="focus-visible:ring-0"
    />
  );
}

interface HumanMessageProps {
  message: Message;
  isLoading: boolean;
  thread?: StreamContext;
  meta?: MessageMetadata;
}

function HumanMessageWithContext(props: HumanMessageProps) {
  const thread = useStreamContext();
  return (
    <HumanMessageContent
      {...props}
      thread={thread}
      meta={thread.getMessagesMetadata(props.message)}
    />
  );
}

export function HumanMessage(props: HumanMessageProps) {
  if (!props.thread) {
    return <HumanMessageWithContext {...props} />;
  }

  return (
    <HumanMessageContent
      {...props}
      thread={props.thread}
      meta={props.meta}
    />
  );
}

function HumanMessageContent({
  message,
  isLoading,
  thread,
  meta,
}: HumanMessageProps & { thread: StreamContext }) {
  const [agentId] = useQueryState("agentId");

  const parentCheckpoint = meta?.firstSeenState?.parent_checkpoint;

  const [isEditing, setIsEditing] = useState(false);
  const [value, setValue] = useState("");
  const contentString = getContentString(message.content);

  const handleSubmitEdit = () => {
    if (!agentId) return;

    setIsEditing(false);

    const newMessage: Message = { type: "human", content: value };
    const { getAgentConfig } = useConfigStore.getState();

    thread.submit(
      { messages: [newMessage] },
      {
        checkpoint: parentCheckpoint,
        streamMode: ["values"],
        optimisticValues: (prev) => {
          const values = meta?.firstSeenState?.values;
          if (!values) return prev;

          return {
            ...values,
            messages: [...(values.messages.slice(0, -1) ?? []), newMessage],
          };
        },
        // Access token is NOT written into metadata here (BTGAI-3847) — the
        // stream's client already carries it as a real Authorization header,
        // and a metadata key here gets copied into LangSmith trace/run
        // metadata.
        config: {
          configurable: getAgentConfig(agentId),
        },
        streamSubgraphs: true,
        streamResumable: true,
      },
    );
  };

  return (
    <div
      className={cn(
        "group ml-auto flex items-center gap-2",
        isEditing && "w-full max-w-xl",
      )}
    >
      <div className={cn("flex flex-col gap-2", isEditing && "w-full")}>
        {isEditing ? (
          <EditableContent
            value={value}
            setValue={setValue}
            onSubmit={handleSubmitEdit}
          />
        ) : (
          <div className="flex flex-col gap-2">
            {/* Render images and files if no text */}
            {Array.isArray(message.content) && message.content.length > 0 && (
              <div className="flex flex-wrap items-start justify-start gap-2">
                {message.content.reduce<React.ReactNode[]>(
                  (acc, block, idx) => {
                    if (isBase64ContentBlock(block)) {
                      acc.push(
                        <MultimodalPreview
                          key={idx}
                          block={block}
                          size="md"
                        />,
                      );
                    }
                    return acc;
                  },
                  [],
                )}
              </div>
            )}
            {/* Render text if present, otherwise fallback to file/image name */}
            {contentString ? (
              <p className="bg-primary text-primary-foreground ml-auto w-fit rounded-2xl rounded-tr-sm px-4 py-2.5 text-left whitespace-pre-wrap shadow-sm">
                {contentString}
              </p>
            ) : null}
          </div>
        )}

        <div
          className={cn(
            "ml-auto flex items-center gap-2 transition-opacity",
            "opacity-0 group-focus-within:opacity-100 group-hover:opacity-100",
            isEditing && "opacity-100",
          )}
        >
          <BranchSwitcher
            branch={meta?.branch}
            branchOptions={meta?.branchOptions}
            onSelect={(branch) => thread.setBranch(branch)}
            isLoading={isLoading}
          />
          <CommandBar
            isLoading={isLoading}
            content={contentString}
            isEditing={isEditing}
            setIsEditing={(c) => {
              if (c) {
                setValue(contentString);
              }
              setIsEditing(c);
            }}
            handleSubmitEdit={handleSubmitEdit}
            isHumanMessage={true}
          />
        </div>
      </div>
    </div>
  );
}
