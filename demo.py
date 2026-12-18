#!/usr/bin/env python3
"""End-to-end demo: create bucket, upload, list, metadata, download, clean up.

Usage: python demo.py my-unique-bucket-name [--keep]
"""
import json
import sys
from pathlib import Path

import s3_manager as m


def main():
    if len(sys.argv) < 2:
        sys.exit("Usage: python demo.py <unique-bucket-name> [--keep]")
    bucket, keep = sys.argv[1], "--keep" in sys.argv
    s3 = m.get_client()

    print("\n[1] Create bucket");           m.create_bucket(s3, bucket)
    print("\n[2] Upload sample files");     m.upload_directory(s3, bucket, "sample_files", prefix="docs")
    print("\n[3] List objects");            m.list_objects(s3, bucket)
    print("\n[4] Metadata of docs/hello.txt")
    print(json.dumps(m.get_metadata(s3, bucket, "docs/hello.txt"), indent=2))
    print("\n[5] Download");                path = m.download_file(s3, bucket, "docs/hello.txt", "downloads")
    print("Downloaded content:", Path(path).read_text().strip())
    print("\n[6] Presigned URL (5 min)");   print(m.presigned_url(s3, bucket, "docs/hello.txt", 300))

    if keep:
        print("\nBucket kept. Remove later with: python s3_manager.py delete-bucket", bucket, "--force")
    else:
        print("\n[7] Clean up");            m.delete_bucket(s3, bucket, force=True)


if __name__ == "__main__":
    main()
