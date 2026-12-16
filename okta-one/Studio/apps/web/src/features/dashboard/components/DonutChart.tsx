"use client";

import { useMemo } from "react";
import Highcharts from "highcharts";
import HighchartsReact from "highcharts-react-official";
import { HueNeutral400 } from "@okta/odyssey-design-tokens";

type DonutChartProps = {
  colors: Record<string, string>;
  statuses: Record<string, number>;
};

const CHART_SIZE = 82;

export function DonutChart({ colors, statuses }: DonutChartProps) {
  const total = Object.values(statuses).reduce((sum, value) => sum + value, 0);
  const options = useMemo<Highcharts.Options>(() => {
    const statusData = Object.entries(statuses)
      .filter(([, value]) => value > 0)
      .map(([name, value]) => [name, value] as [string, number]);
    const isEmpty = total === 0;
    const data = isEmpty
      ? ([{ color: HueNeutral400, name: "No data", y: 1 }] as const)
      : statusData;

    return {
      accessibility: { enabled: false },
      chart: {
        animation: false,
        backgroundColor: "transparent",
        height: CHART_SIZE,
        spacing: [0, 0, 0, 0],
        type: "pie",
      },
      colors: isEmpty
        ? [HueNeutral400]
        : statusData.map(([name]) => colors[name]),
      credits: { enabled: false },
      legend: { enabled: false },
      plotOptions: {
        pie: {
          borderRadius: 0,
          borderWidth: 0,
          colorByPoint: true,
          dataLabels: {
            enabled: false,
          },
          innerSize: "70%",
          center: ["50%", "50%"],
          size: "100%",
        },
      },
      series: [{ data, name: "Status", type: "pie" }],
      title: { text: undefined },
      tooltip: {
        enabled: !isEmpty,
        pointFormat: "<b>{point.y}</b>",
      },
    };
  }, [colors, statuses, total]);

  return (
    <div
      aria-label={`${total} total`}
      role="img"
      style={{ height: CHART_SIZE, position: "relative", width: "100%" }}
    >
      <HighchartsReact
        highcharts={Highcharts}
        options={options}
      />
      <span
        aria-hidden
        style={{
          fontSize: "1.25rem",
          fontWeight: 700,
          inset: 0,
          alignItems: "center",
          display: "flex",
          justifyContent: "center",
          pointerEvents: "none",
          position: "absolute",
        }}
      >
        {total}
      </span>
    </div>
  );
}
