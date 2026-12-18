#!/usr/bin/env python3
"""Cloud file storage with Amazon S3 and Boto3.

Library + command line tool for bucket management, uploads, downloads and
metadata extraction.  Credentials are never hard coded: Boto3 reads them from
environment variables, ~/.aws/credentials (aws configure) or an IAM role.

Examples:
    python s3_manager.py create-bucket my-unique-bucket-123
    python s3_manager.py upload my-unique-bucket-123 sample_files/hello.txt
    python s3_manager.py list my-unique-bucket-123
    python s3_manager.py metadata my-unique-bucket-123 hello.txt
    python s3_manager.py download my-unique-bucket-123 hello.txt --dest downloads/
"""
import argparse
import json
import logging
import mimetypes
import os
import sys
from pathlib import Path

import boto3
from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError

try:  # optional: load AWS_PROFILE / AWS_REGION from a local .env file
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger("s3_manager")

DEFAULT_REGION = os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION") or "ap-south-1"


def get_client(region=None):
    """Create an S3 client using the default credential chain."""
    session = boto3.Session(profile_name=os.getenv("AWS_PROFILE"))
    return session.client("s3", region_name=region or DEFAULT_REGION)


def human_size(num):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if num < 1024 or unit == "TB":
            return f"{num:.0f} {unit}" if unit == "B" else f"{num:.2f} {unit}"
        num /= 1024


# ---------------------------------------------------------------- buckets
def create_bucket(s3, name, region=None):
    """Create a private bucket with public access blocked and versioning on."""
    region = region or DEFAULT_REGION
    params = {"Bucket": name}
    if region != "us-east-1":  # us-east-1 must NOT send a LocationConstraint
        params["CreateBucketConfiguration"] = {"LocationConstraint": region}
    s3.create_bucket(**params)
    s3.put_public_access_block(
        Bucket=name,
        PublicAccessBlockConfiguration={
            "BlockPublicAcls": True,
            "IgnorePublicAcls": True,
            "BlockPublicPolicy": True,
            "RestrictPublicBuckets": True,
        },
    )
    s3.put_bucket_versioning(Bucket=name, VersioningConfiguration={"Status": "Enabled"})
    log.info("Created private bucket '%s' in %s (versioning on)", name, region)


def list_buckets(s3):
    for b in s3.list_buckets().get("Buckets", []):
        print(f"{b['Name']:<45} created {b['CreationDate']:%Y-%m-%d %H:%M}")


def delete_bucket(s3, name, force=False):
    """Delete a bucket. With force, remove every object and version first."""
    if force:
        paginator = s3.get_paginator("list_object_versions")
        for page in paginator.paginate(Bucket=name):
            items = page.get("Versions", []) + page.get("DeleteMarkers", [])
            if items:
                s3.delete_objects(
                    Bucket=name,
                    Delete={"Objects": [{"Key": i["Key"], "VersionId": i["VersionId"]} for i in items]},
                )
    s3.delete_bucket(Bucket=name)
    log.info("Deleted bucket '%s'", name)


# ---------------------------------------------------------------- objects
def upload_file(s3, bucket, path, key=None):
    """Upload one file with its content type and server-side encryption."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"No such file: {path}")
    key = key or path.name
    content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    s3.upload_file(
        str(path), bucket, key,
        ExtraArgs={"ContentType": content_type, "ServerSideEncryption": "AES256"},
    )
    log.info("Uploaded %s -> s3://%s/%s (%s)", path, bucket, key, human_size(path.stat().st_size))
    return key


def upload_directory(s3, bucket, folder, prefix=""):
    """Upload every file under a folder, keeping relative paths as keys."""
    folder = Path(folder)
    if not folder.is_dir():
        raise NotADirectoryError(f"No such folder: {folder}")
    count = 0
    for f in sorted(p for p in folder.rglob("*") if p.is_file()):
        key = (prefix.rstrip("/") + "/" if prefix else "") + f.relative_to(folder).as_posix()
        upload_file(s3, bucket, f, key)
        count += 1
    log.info("Uploaded %d file(s)", count)


def list_objects(s3, bucket, prefix=""):
    paginator = s3.get_paginator("list_objects_v2")
    total = count = 0
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            print(f"{obj['LastModified']:%Y-%m-%d %H:%M}  {human_size(obj['Size']):>10}  {obj['Key']}")
            total += obj["Size"]
            count += 1
    print(f"-- {count} object(s), {human_size(total)} total")


def download_file(s3, bucket, key, dest="downloads"):
    """Download an object. dest may be a folder or a full file path."""
    dest = Path(dest)
    if dest.suffix == "" or dest.is_dir():
        dest = dest / Path(key).name
    dest.parent.mkdir(parents=True, exist_ok=True)
    s3.download_file(bucket, key, str(dest))
    log.info("Downloaded s3://%s/%s -> %s", bucket, key, dest)
    return dest


def get_metadata(s3, bucket, key):
    """Return object metadata using HEAD (no data is downloaded)."""
    r = s3.head_object(Bucket=bucket, Key=key)
    return {
        "key": key,
        "size_bytes": r["ContentLength"],
        "size_human": human_size(r["ContentLength"]),
        "content_type": r.get("ContentType"),
        "last_modified": r["LastModified"].isoformat(),
        "etag": r.get("ETag", "").strip('"'),
        "storage_class": r.get("StorageClass", "STANDARD"),
        "encryption": r.get("ServerSideEncryption", "none"),
        "version_id": r.get("VersionId"),
        "custom_metadata": r.get("Metadata", {}),
    }


def presigned_url(s3, bucket, key, expires=3600):
    """Temporary download link for a private object."""
    return s3.generate_presigned_url(
        "get_object", Params={"Bucket": bucket, "Key": key}, ExpiresIn=expires
    )


def delete_object(s3, bucket, key):
    s3.delete_object(Bucket=bucket, Key=key)
    log.info("Deleted s3://%s/%s", bucket, key)


# ---------------------------------------------------------------- CLI
def build_parser():
    p = argparse.ArgumentParser(description="Amazon S3 file storage manager (Boto3)")
    p.add_argument("--region", default=None, help=f"AWS region (default {DEFAULT_REGION})")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("create-bucket"); s.add_argument("bucket")
    sub.add_parser("list-buckets")
    s = sub.add_parser("delete-bucket"); s.add_argument("bucket"); s.add_argument("--force", action="store_true", help="empty the bucket first")
    s = sub.add_parser("upload"); s.add_argument("bucket"); s.add_argument("file"); s.add_argument("--key")
    s = sub.add_parser("upload-dir"); s.add_argument("bucket"); s.add_argument("folder"); s.add_argument("--prefix", default="")
    s = sub.add_parser("list"); s.add_argument("bucket"); s.add_argument("--prefix", default="")
    s = sub.add_parser("download"); s.add_argument("bucket"); s.add_argument("key"); s.add_argument("--dest", default="downloads")
    s = sub.add_parser("metadata"); s.add_argument("bucket"); s.add_argument("key")
    s = sub.add_parser("presign"); s.add_argument("bucket"); s.add_argument("key"); s.add_argument("--expires", type=int, default=3600, help="seconds")
    s = sub.add_parser("delete"); s.add_argument("bucket"); s.add_argument("key")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    s3 = get_client(args.region)
    try:
        if args.cmd == "create-bucket":
            create_bucket(s3, args.bucket, args.region)
        elif args.cmd == "list-buckets":
            list_buckets(s3)
        elif args.cmd == "delete-bucket":
            delete_bucket(s3, args.bucket, args.force)
        elif args.cmd == "upload":
            upload_file(s3, args.bucket, args.file, args.key)
        elif args.cmd == "upload-dir":
            upload_directory(s3, args.bucket, args.folder, args.prefix)
        elif args.cmd == "list":
            list_objects(s3, args.bucket, args.prefix)
        elif args.cmd == "download":
            download_file(s3, args.bucket, args.key, args.dest)
        elif args.cmd == "metadata":
            print(json.dumps(get_metadata(s3, args.bucket, args.key), indent=2))
        elif args.cmd == "presign":
            print(presigned_url(s3, args.bucket, args.key, args.expires))
        elif args.cmd == "delete":
            delete_object(s3, args.bucket, args.key)
    except NoCredentialsError:
        log.error("No AWS credentials found. Run 'aws configure' or set AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY.")
        return 1
    except ClientError as e:
        err = e.response.get("Error", {})
        log.error("AWS error %s: %s", err.get("Code"), err.get("Message"))
        return 1
    except (BotoCoreError, OSError) as e:
        log.error("%s", e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
