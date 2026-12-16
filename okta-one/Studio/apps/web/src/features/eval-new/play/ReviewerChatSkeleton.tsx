"use client";

import { LoadingSkeleton, SkeletonShimmer } from "@/components/common/feedback";

export function ReviewerChatSkeleton() {
  return (
    <div
      className="grid h-dvh min-h-0 grid-cols-1 overflow-hidden bg-[var(--ods-palette-neutral-white)] md:grid-cols-[300px_minmax(0,1fr)]"
      aria-busy="true"
      aria-label="SME chat"
      data-testid="reviewer-chat-skeleton"
    >
      <span
        className="sr-only"
        role="status"
        aria-label="Loading SME chat"
      >
        Loading SME chat
      </span>
      <aside className="hidden h-dvh min-h-0 border-r px-6 py-7 md:flex md:flex-col">
        <SkeletonShimmer
          width="55%"
          height={28}
        />
        <div className="mt-10">
          <SkeletonShimmer height={42} />
        </div>
        <div className="mt-10 flex flex-col gap-5">
          <SkeletonShimmer
            width="38%"
            height={14}
          />
          <SkeletonShimmer height={54} />
          <SkeletonShimmer height={54} />
          <SkeletonShimmer height={54} />
        </div>
        <div className="mt-auto flex items-center gap-3 border-t pt-5">
          <SkeletonShimmer
            width={36}
            height={36}
          />
          <div className="flex min-w-0 flex-1 flex-col gap-2">
            <SkeletonShimmer
              width="62%"
              height={14}
            />
            <SkeletonShimmer
              width="42%"
              height={12}
            />
          </div>
        </div>
      </aside>
      <section className="flex h-dvh min-h-0 flex-col overflow-hidden px-5 md:px-10 lg:px-16">
        <header className="mx-auto flex min-h-20 w-full max-w-[1038px] shrink-0 items-center md:min-h-[140px] md:items-start md:pt-14">
          <div className="flex w-full max-w-md flex-col gap-2">
            <SkeletonShimmer
              width="58%"
              height={24}
            />
            <SkeletonShimmer
              width="38%"
              height={14}
            />
          </div>
        </header>
        <div className="mx-auto flex min-h-0 w-full max-w-[1038px] flex-1 flex-col gap-8 overflow-hidden py-6">
          <div className="ml-auto w-[min(72%,32rem)]">
            <SkeletonShimmer height={58} />
          </div>
          <div className="flex w-[min(82%,46rem)] flex-col gap-3">
            <SkeletonShimmer
              width="34%"
              height={22}
            />
            <SkeletonShimmer height={18} />
            <SkeletonShimmer
              width="88%"
              height={18}
            />
            <SkeletonShimmer
              width="64%"
              height={18}
            />
          </div>
          <div className="ml-auto w-[min(64%,28rem)]">
            <SkeletonShimmer height={52} />
          </div>
          <div className="flex w-[min(76%,42rem)] flex-col gap-3">
            <SkeletonShimmer
              width="28%"
              height={20}
            />
            <SkeletonShimmer height={18} />
            <SkeletonShimmer
              width="84%"
              height={18}
            />
          </div>
        </div>
        <div className="mx-auto w-full max-w-[1038px] shrink-0 pb-6 md:pb-10">
          <SkeletonShimmer height={46} />
        </div>
      </section>
    </div>
  );
}

export function ReviewerConversationSkeleton({
  label = "Loading conversation",
}: {
  label?: string;
}) {
  return (
    <LoadingSkeleton label={label}>
      <div
        className="flex min-h-full flex-col gap-8 py-4 md:gap-10 md:py-6"
        data-testid="conversation-loading-content"
      >
        <div
          className="ml-auto w-[min(72%,32rem)]"
          data-testid="question-loading"
        >
          <SkeletonShimmer height={48} />
        </div>
        <div className="flex w-[min(82%,46rem)] flex-col gap-3">
          <SkeletonShimmer
            width="28%"
            height={18}
          />
          <SkeletonShimmer height={18} />
          <SkeletonShimmer
            width="92%"
            height={18}
          />
          <SkeletonShimmer
            width="68%"
            height={18}
          />
          <div className="mt-2 flex gap-3">
            <SkeletonShimmer
              width={28}
              height={28}
            />
            <SkeletonShimmer
              width={28}
              height={28}
            />
            <SkeletonShimmer
              width={28}
              height={28}
            />
          </div>
        </div>
        <div
          className="ml-auto w-[min(64%,28rem)]"
          data-testid="question-loading"
        >
          <SkeletonShimmer height={48} />
        </div>
        <div className="flex w-[min(78%,42rem)] flex-col gap-3">
          <SkeletonShimmer
            width="24%"
            height={18}
          />
          <SkeletonShimmer height={18} />
          <SkeletonShimmer
            width="86%"
            height={18}
          />
          <SkeletonShimmer
            width="58%"
            height={18}
          />
          <div className="mt-2 flex gap-3">
            <SkeletonShimmer
              width={28}
              height={28}
            />
            <SkeletonShimmer
              width={28}
              height={28}
            />
            <SkeletonShimmer
              width={28}
              height={28}
            />
          </div>
        </div>
      </div>
    </LoadingSkeleton>
  );
}
