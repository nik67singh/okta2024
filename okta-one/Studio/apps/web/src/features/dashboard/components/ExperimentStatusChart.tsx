"use client";

import { useMemo } from "react";
import Highcharts from "highcharts";
import HighchartsReact from "highcharts-react-official";

type ExperimentStatusChartProps = {
  failed: number;
  passed: number;
};

export function ExperimentStatusChart({
  failed,
  passed,
}: ExperimentStatusChartProps) {
  const options = useMemo<Highcharts.Options>(
    () => ({
      accessibility: { enabled: false },
      chart: { backgroundColor: "transparent", height: 240, type: "bar" },
      credits: { enabled: false },
      legend: { enabled: false },
      series: [
        {
          data: [
            { color: "#64b9c2", y: passed },
            { color: "#ff5147", y: failed },
          ],
          type: "bar",
        },
      ],
      title: { text: undefined },
      xAxis: {
        categories: ["Successful", "Failed"],
        title: { text: "Status of experiments" },
      },
      yAxis: { allowDecimals: false, min: 0, title: { text: "Quantity" } },
    }),
    [failed, passed],
  );

  return (
    <div
      aria-label={`${passed} successful and ${failed} failed experiments`}
      role="img"
    >
      <HighchartsReact
        highcharts={Highcharts}
        options={options}
      />
    </div>
  );
}
