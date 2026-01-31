import csv
import json
import os
from pathlib import Path
from typing import List
from urllib.parse import urlunparse, urlparse

ASSETS_RESULTS_PATH = Path("./assets/results/")
OUTPUT_FILE = "./output/task2/evaluation.csv"

def normalize_url(url: str) -> str:
    # Remove scheme (http/https)
    parsed = urlparse(url)
    scheme = ''  # ignore scheme for comparison
    netloc = parsed.netloc
    path = parsed.path.rstrip('/')  # remove trailing slash

    # If no hostname (sometimes comes in path), adjust
    if not netloc:
        # Could be like "xyz.com/..." without scheme
        parts = parsed.path.split('/', 1)
        netloc = parts[0]
        path = '' if len(parts) == 1 else parts[1].rstrip('/')

    # Add www if missing
    if not netloc.startswith('www.'):
        netloc = 'www.' + netloc

    # Rebuild URL (no scheme, no slash at end)
    rebuilt = urlunparse(('', netloc, path, '', '', ''))

    return rebuilt

def re_rank(original_ranks: List[int]) -> List[int]:
    """
    Re-rank the original ranks in ascending order.
    Example: [7, 10, 6, 1, 3] -> [4, 5, 3, 1, 2]
    """
    sorted_ranks = sorted(original_ranks)
    return [sorted_ranks.index(x) + 1 for x in original_ranks]

def spearman_rho(urls_a: List[str], urls_b: List[str]) -> float:
    norm_a = [normalize_url(u) for u in urls_a]
    norm_b = [normalize_url(u) for u in urls_b]

    common_urls = [url for url in norm_a if url in norm_b]
    n = len(common_urls)
    if n == 0:
        return 0.0
    if n == 1:
        rank_a = norm_a.index(common_urls[0]) + 1
        rank_b = norm_b.index(common_urls[0]) + 1
        return 1.0 if rank_a == rank_b else 0.0

    rank_a = [norm_a.index(url) + 1 for url in common_urls]
    rank_b = [norm_b.index(url) + 1 for url in common_urls]

    print(f"norm_a: {norm_a}")
    print(f"norm_b: {norm_b}")
    print(f"rank_a: {rank_a}")
    print(f"rank_b: {rank_b}")

    # Re-rank in ascending order
    re_rank_a = re_rank(rank_a)
    re_rank_b = re_rank(rank_b)

    # Compute d and d^2
    d_squared = [(a - b) ** 2 for a, b in zip(re_rank_a, re_rank_b)]

    # Spearman coefficient
    rho = 1 - (6 * sum(d_squared)) / (n * (n ** 2 - 1))
    return rho

def overlap_with_baseline(urls_a: List[str], urls_baseline: List[str]) -> (int, float):
    norm_a = set(normalize_url(u) for u in urls_a)
    norm_baseline = set(normalize_url(u) for u in urls_baseline)

    intersection = norm_a & norm_baseline
    if not urls_a:  # avoid division by zero
        return 0, 0.0
    overlap_percentage = len(intersection) / len(norm_baseline) * 100
    return len(intersection), overlap_percentage

def load_results(engine):
    path = ASSETS_RESULTS_PATH / f"{engine}_Result2.json"
    if not path.exists():
        return {}
    with open(path, "r") as f:
        return json.load(f)

if __name__ == "__main__":
    # engines = ['Bing', 'Yahoo!', 'Ask', 'DuckDuckGo']
    engines = ["Yahoo!"]
    baseline = load_results("Google")

    # Header as you described
    rows = [("Queries",
             "Number of Overlapping Results",
             "Percent Overlap",
             "Spearman Coefficient")]

    for engine in engines:
        results = load_results(engine)

        nums, overlap_rates, spearman_rhos = [], [], []

        for idx, query in enumerate(baseline.keys()):
            print(f"{idx}: {query}")
            result_urls = results.get(query, [])
            baseline_urls = baseline.get(query, [])

            num, overlap_rate = overlap_with_baseline(result_urls, baseline_urls)
            rho = spearman_rho(result_urls, baseline_urls)

            nums.append(num)
            overlap_rates.append(overlap_rate)
            spearman_rhos.append(rho)
            rows.append((f"Query {idx + 1}", num, overlap_rate, rho))
            print(f"Query {idx + 1}", num, overlap_rate, rho)

        # if nums:
        #     valid_rhos = [r for r in spearman_rhos if not np.isnan(r)]
        #     avg_num = sum(nums) / len(nums)
        #     avg_overlap = sum(overlap_rates) / len(overlap_rates)
        #     avg_rho = sum(valid_rhos) / len(valid_rhos) if valid_rhos else float('nan')
        #     rows.append(("Averages", avg_num, avg_overlap, avg_rho))
        if nums:
            avg_num = sum(nums) / len(nums)
            avg_overlap = sum(overlap_rates) / len(overlap_rates)
            avg_rho = sum(spearman_rhos) / len(spearman_rhos)
            rows.append(("Averages", avg_num, avg_overlap, avg_rho))

    # Write summary CSV
    os.makedirs("./output/task2", exist_ok=True)
    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerows(rows)

    print(f"Summary CSV file generated: {OUTPUT_FILE}")