# Cloud File Storage Using Amazon S3 (Python + Boto3)

Command line tool and Python module for cloud file storage on Amazon S3: bucket management, automated upload and download, and metadata extraction, using an IAM user with least-privilege permissions.

## Structure

```
s3-cloud-storage/
├── s3_manager.py      # Library + CLI (all features)
├── demo.py            # End-to-end demo that cleans up after itself
├── iam-policy.json    # Least-privilege policy for the IAM user
├── requirements.txt
├── .env.example       # Profile/region only, never keys
├── sample_files/      # Files used by the demo
└── downloads/         # Default download folder
```

## 1. AWS setup (console)

**Create the IAM user**
1. IAM > Users > Create user, name `s3-project-user`. Leave console access off.
2. Permissions > Create policy > JSON. Paste `iam-policy.json` after replacing `YOUR-PREFIX` with a prefix you own, e.g. `yourname-s3proj`. Name it `S3ProjectAccess`, then attach it to the user.
3. User > Security credentials > Create access key > "Command Line Interface". Download the keys.

**Configure credentials locally**
```bash
aws configure --profile s3-project      # paste the keys, region ap-south-1
```
Keys then live in `~/.aws/credentials`, outside the project folder. Never commit them.

## 2. Install and run

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # sets AWS_PROFILE and AWS_REGION
```

Bucket names must be globally unique and start with your policy prefix, e.g. `yourname-s3proj-001`.

```bash
python demo.py yourname-s3proj-001            # full flow, deletes the bucket at the end
python demo.py yourname-s3proj-001 --keep     # keep the bucket
```

### Commands

| Task | Command |
|---|---|
| Create bucket | `python s3_manager.py create-bucket BUCKET` |
| List buckets | `python s3_manager.py list-buckets` |
| Upload file | `python s3_manager.py upload BUCKET sample_files/hello.txt --key docs/hello.txt` |
| Upload folder | `python s3_manager.py upload-dir BUCKET sample_files --prefix docs` |
| List objects | `python s3_manager.py list BUCKET --prefix docs/` |
| Download | `python s3_manager.py download BUCKET docs/hello.txt --dest downloads/` |
| Metadata | `python s3_manager.py metadata BUCKET docs/hello.txt` |
| Temporary link | `python s3_manager.py presign BUCKET docs/hello.txt --expires 300` |
| Delete object | `python s3_manager.py delete BUCKET docs/hello.txt` |
| Delete bucket | `python s3_manager.py delete-bucket BUCKET --force` |

Metadata output includes size, content type, last modified, ETag, storage class, encryption, version ID and custom metadata.

## Security design

- **Least privilege:** the IAM policy allows only the S3 actions the scripts need, only on buckets matching your prefix.
- **No hard-coded secrets:** Boto3 uses the credential chain (profile, environment, IAM role). `.env` holds only the profile name and is git-ignored.
- **Private buckets:** every new bucket has all four Block Public Access settings on.
- **Encryption:** uploads request SSE-S3 (AES-256) encryption at rest, and Boto3 talks to S3 over HTTPS.
- **Versioning** is on, so overwrites and deletes are recoverable. `--force` deletes all versions.
- **Sharing:** presigned URLs give time-limited access without making objects public.
- Rotate or delete access keys you no longer need.

## Troubleshooting

| Error | Cause |
|---|---|
| `NoCredentialsError` / "No AWS credentials found" | Run `aws configure --profile s3-project`, check `AWS_PROFILE` |
| `AccessDenied` | Bucket name doesn't match the policy prefix, or policy not attached |
| `BucketAlreadyExists` | Name taken globally. Add a random suffix |
| `IllegalLocationConstraintException` | Region mismatch. Use the same `--region` as your config |
| `NoSuchKey` | Wrong object key. Check with `list` |

## Clean up

```bash
python s3_manager.py delete-bucket BUCKET --force
```
Then deactivate and delete the access key in IAM if you're done.

## References

[Boto3 S3 documentation](https://boto3.amazonaws.com/v1/documentation/api/latest/reference/services/s3.html)
