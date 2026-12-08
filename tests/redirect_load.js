import http from "k6/http";
import { Rate } from "k6/metrics";

const cacheHits = new Rate("cache_hit_rate");
const correctRedirects = new Rate("correct_redirect_rate");
const codes = (__ENV.LINK_CODES || "").split(",").filter(Boolean);
const destination = "https://example.com/";

if (codes.length !== 10) {
    throw new Error("Create 10 links and set LINK_CODES before running k6.");
}

export const options = {
    vus: 5,
    duration: "90s",
    maxRedirects: 0,
    summaryTrendStats: ["avg", "p(95)", "p(99)", "max"],
    thresholds: {
        cache_hit_rate: ["rate>0.90"],
        correct_redirect_rate: ["rate==1"],
    },
};

export default function () {
    let code = codes[0];
    if (Math.random() >= 0.90) {
        const index = 1 + Math.floor(Math.random() * (codes.length - 1));
        code = codes[index];
    }

    const response = http.get(`http://127.0.0.1:8001/${code}`);
    const correct = response.status === 302 &&
        response.headers["Location"] === destination;

    correctRedirects.add(correct);
    cacheHits.add(correct && response.headers["X-Cache"] === "HIT");
}