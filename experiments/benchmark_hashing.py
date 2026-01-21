import hashlib
import time
import os
from pathlib import Path

def benchmark_hashes(file_path: Path):
    with open(file_path, "rb") as f:
        data = f.read()

    # Benchmark MD5
    start = time.perf_counter()
    md5_hash = hashlib.md5()
    md5_hash.update(data)
    md5_result = md5_hash.hexdigest()
    md5_time = time.perf_counter() - start

    # Benchmark SHA-256
    start = time.perf_counter()
    sha256_hash = hashlib.sha256()
    sha256_hash.update(data)
    sha256_result = sha256_hash.hexdigest()
    sha256_time = time.perf_counter() - start

    return {
        "size_mb": len(data) / (1024 * 1024),
        "md5_time": md5_time,
        "sha256_time": sha256_time,
        "ratio": sha256_time / md5_time if md5_time > 0 else 0
    }

def main():
    test_dir = Path("dist/benchmark_temp")
    test_dir.mkdir(parents=True, exist_ok=True)
    
    # 1MB and 50MB files
    files = [
        (test_dir / "test_1mb.bin", 1),
        (test_dir / "test_50mb.bin", 50)
    ]
    
    print(f"{'Size (MB)':<10} | {'MD5 (s)':<10} | {'SHA-256 (s)':<10} | {'Ratio (SHA/MD5)':<15}")
    print("-" * 55)
    
    for path, size_mb in files:
        if not path.exists():
            with open(path, "wb") as f:
                f.write(os.urandom(size_mb * 1024 * 1024))
        
        # Warm-up
        benchmark_hashes(path)
        
        # Run 5 times and average
        results = [benchmark_hashes(path) for _ in range(5)]
        avg_md5 = sum(r["md5_time"] for r in results) / 5
        avg_sha256 = sum(r["sha256_time"] for r in results) / 5
        
        print(f"{size_mb:<10} | {avg_md5:<10.6f} | {avg_sha256:<10.6f} | {avg_sha256/avg_md5:<15.2f}")

    # Clean up
    # for path, _ in files:
    #     path.unlink()

if __name__ == "__main__":
    main()
