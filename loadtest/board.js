// k6 load test for the targets in the proposal: p95 < 300 ms at 50 virtual users,
// and no failed requests (429s from the per-device limit are expected, not failures).
//
//   k6 run -e BASE_URL=http://outagewatch.localtest.me:8088 loadtest/board.js
import http from "k6/http";
import { check, sleep } from "k6";

const BASE = __ENV.BASE_URL || "http://localhost:8080";
const AREAS = ["Molyko", "Great Soppo", "Bonduma", "Buea Town", "Mile 17",
               "Bokwango", "Muea", "Bomaka", "Check Point", "Clerks Quarters"];

http.setResponseCallback(http.expectedStatuses(200, 202, 429));

export const options = {
  scenarios: {
    residents: {
      executor: "ramping-vus",
      stages: [
        { duration: "30s", target: 50 },
        { duration: "2m", target: 50 },
        { duration: "15s", target: 0 },
      ],
    },
  },
  thresholds: {
    http_req_failed: ["rate<0.01"],
    "http_req_duration{endpoint:board}": ["p(95)<300"],
    "http_req_duration{endpoint:report}": ["p(95)<300"],
  },
};

export default function () {
  // Most visits only look at the board; about 1 in 5 also sends a report.
  const board = http.get(`${BASE}/api/incidents`, { tags: { endpoint: "board" } });
  check(board, { "board is 200": (r) => r.status === 200 });

  if (Math.random() < 0.2) {
    const body = JSON.stringify({
      area: AREAS[Math.floor(Math.random() * AREAS.length)],
      utility: Math.random() < 0.7 ? "power" : "water",
    });
    const res = http.post(`${BASE}/api/reports`, body, {
      headers: { "Content-Type": "application/json", "X-Device-Id": `k6-${__VU}-${__ITER}` },
      tags: { endpoint: "report" },
    });
    check(res, { "report accepted or limited": (r) => r.status === 202 || r.status === 429 });
  }
  sleep(1 + Math.random() * 2);
}
