"""Where uploaded resumes and candidate sheets are kept.

On your computer: in DATA_DIR/resumes. When RESUME_BUCKET is set: in that bucket (a folder in online storage) on Neon. The
hosted app needs that, because Render's free plan deletes the server's own files on every restart.

Everywhere else in the app, a file is a path: RESUME_DIR/<opening>/<ranking>/<file name>. In the bucket it has the same name,
starting at "resumes/".
"""
import logging
import os
import shutil
from functools import lru_cache
from pathlib import Path

from . import config

log = logging.getLogger(__name__)

SETTINGS = ("AWS_ENDPOINT_URL_S3", "AWS_REGION", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY")  # the names Neon uses


@lru_cache(maxsize=1)
def _storage():
    import boto3  # only loaded when it's needed: it's large
    from botocore.config import Config
    return boto3.client("s3", region_name=os.environ["AWS_REGION"], endpoint_url=os.environ["AWS_ENDPOINT_URL_S3"],
                        aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"], aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
                        config=Config(connect_timeout=10, read_timeout=30, retries={"max_attempts": 4, "mode": "standard"},
                                      s3={"addressing_style": "path"}))


def _key(path):
    # Only the last three parts, so that files are still found if DATA_DIR is moved
    return "/".join(["resumes", *Path(path).parts[-3:]])


def check_ready():
    """Stop at startup with a clear message if the bucket is set up wrong, instead of losing resumes later."""
    if not config.RESUME_BUCKET:
        return
    missing = [name for name in SETTINGS if not os.getenv(name)]
    if missing:
        raise SystemExit(f"RESUME_BUCKET is set, but these settings are missing: {', '.join(missing)}. See README.md.")
    try:
        _storage().list_objects_v2(Bucket=config.RESUME_BUCKET, Prefix="resumes/", MaxKeys=1)
    except Exception as e:
        raise SystemExit(f"Can't open the bucket {config.RESUME_BUCKET!r} for resumes. Check the AWS_... settings.\n{e}")


def save(path, data):
    if config.RESUME_BUCKET:
        _storage().put_object(Bucket=config.RESUME_BUCKET, Key=_key(path), Body=data)
    else:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_bytes(data)


def read(path):
    """The file's contents. Raises FileNotFoundError if it's gone."""
    if not config.RESUME_BUCKET:
        return Path(path).read_bytes()
    from botocore.exceptions import ClientError
    try:
        return _storage().get_object(Bucket=config.RESUME_BUCKET, Key=_key(path))["Body"].read()
    except ClientError as e:
        if e.response["Error"]["Code"] in ("NoSuchKey", "404"):
            raise FileNotFoundError(Path(path).name) from None
        raise


def delete_opening(opening_id):
    """Delete every file of an opening."""
    if config.RESUME_BUCKET:
        try:
            pages = _storage().get_paginator("list_objects_v2").paginate(Bucket=config.RESUME_BUCKET, Prefix=f"resumes/{int(opening_id)}/")
            for page in pages:
                if found := page.get("Contents"):  # at most 1,000, which is also the most that can be deleted at once
                    done = _storage().delete_objects(Bucket=config.RESUME_BUCKET, Delete={"Objects": [{"Key": o["Key"]} for o in found]})
                    if done.get("Errors"):
                        raise RuntimeError(f"{len(done['Errors'])} files are left")
        except Exception:  # the opening itself is already deleted, so there's nothing for HR to undo
            log.exception("Could not delete all files of opening %s. They're in the bucket, in resumes/%s/", opening_id, opening_id)
    shutil.rmtree(config.RESUME_DIR / str(opening_id), ignore_errors=True)
