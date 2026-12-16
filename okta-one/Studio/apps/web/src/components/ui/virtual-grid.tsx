"use client";

import { useVirtualizer } from "@tanstack/react-virtual";
import { useRef } from "react";

interface VirtualGridProps<T> {
  items: T[];
  columns: number;
  estimateRowHeight?: number; // Optional, will measure actual height
  renderItem: (item: T, index: number) => React.ReactNode;
  className?: string;
  gap?: number;
}

/**
 * Virtual scrolling grid component for performance optimization.
 * Renders items in a grid layout, only showing rows visible in the viewport.
 *
 * Uses dynamic height measurement for accurate spacing - no fixed heights!
 *
 * Perfect for agent cards, tool cards, etc. displayed in a responsive grid.
 *
 * @example
 * <VirtualGrid
 *   items={agents}
 *   columns={3}
 *   gap={16}
 *   renderItem={(agent) => <AgentCard agent={agent} />}
 *   className="grid gap-4 md:grid-cols-2 lg:grid-cols-3"
 * />
 */
export function VirtualGrid<T>({
  items,
  columns,
  estimateRowHeight = 250, // Default estimate, will auto-adjust
  renderItem,
  className = "",
  gap = 16,
}: VirtualGridProps<T>) {
  const parentRef = useRef<HTMLDivElement>(null);
  const measurementRef = useRef<Map<number, number>>(new Map());

  // Calculate number of rows
  const rowCount = Math.ceil(items.length / columns);

  const virtualizer = useVirtualizer({
    count: rowCount,
    getScrollElement: () => parentRef.current,
    estimateSize: (index) => {
      // Use measured height if available, otherwise use estimate
      return measurementRef.current.get(index) || estimateRowHeight;
    },
    measureElement: (element) => {
      // Dynamically measure actual element height
      return element.getBoundingClientRect().height;
    },
    gap,
    overscan: 2,
  });

  return (
    <div
      ref={parentRef}
      className={className}
      style={{
        height: "100%",
        width: "100%",
        overflow: "auto",
      }}
    >
      <div
        style={{
          height: `${virtualizer.getTotalSize()}px`,
          width: "100%",
          position: "relative",
        }}
      >
        {virtualizer.getVirtualItems().map((virtualRow) => {
          const startIndex = virtualRow.index * columns;
          const rowItems = items.slice(startIndex, startIndex + columns);

          return (
            <div
              key={virtualRow.key}
              data-index={virtualRow.index}
              ref={(node) => {
                if (node) {
                  // Measure and store actual height
                  virtualizer.measureElement(node);
                  const height = node.getBoundingClientRect().height;
                  measurementRef.current.set(virtualRow.index, height);
                }
              }}
              style={{
                position: "absolute",
                top: 0,
                left: 0,
                width: "100%",
                transform: `translateY(${virtualRow.start}px)`,
              }}
            >
              <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
                {rowItems.map((item, colIndex) => (
                  <div key={startIndex + colIndex}>
                    {renderItem(item, startIndex + colIndex)}
                  </div>
                ))}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
