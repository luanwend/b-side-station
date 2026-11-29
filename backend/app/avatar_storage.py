import io
import os
from pathlib import Path

from flask import current_app, redirect, send_from_directory


class LocalAvatarStorage:
    def __init__(self, folder):
        self.folder = Path(folder)

    def save(self, filename, data):
        self.folder.mkdir(parents=True, exist_ok=True)
        temporary = self.folder / ("." + filename + ".tmp")
        destination = self.folder / filename
        temporary.write_bytes(data)
        os.replace(temporary, destination)

    def delete(self, filename):
        try:
            (self.folder / filename).unlink()
        except FileNotFoundError:
            pass
        except OSError:
            current_app.logger.warning("Could not delete avatar %s.", filename)

    def response(self, filename):
        return send_from_directory(
            self.folder,
            filename,
            mimetype="image/webp",
            max_age=31536000,
        )


class S3AvatarStorage:
    def __init__(self):
        import boto3

        self.bucket = current_app.config["S3_BUCKET"]
        self.client = boto3.client(
            "s3",
            endpoint_url=current_app.config.get("S3_ENDPOINT_URL"),
            region_name=current_app.config.get("S3_REGION"),
        )

    @staticmethod
    def key(filename):
        return "avatars/" + filename

    def save(self, filename, data):
        self.client.upload_fileobj(
            io.BytesIO(data),
            self.bucket,
            self.key(filename),
            ExtraArgs={
                "ContentType": "image/webp",
                "CacheControl": "public, max-age=31536000, immutable",
            },
        )

    def delete(self, filename):
        self.client.delete_object(Bucket=self.bucket, Key=self.key(filename))

    def response(self, filename):
        url = self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": self.key(filename)},
            ExpiresIn=300,
        )
        return redirect(url, code=302)


def backend():
    if current_app.config.get("AVATAR_STORAGE_BACKEND") == "s3":
        return S3AvatarStorage()
    return LocalAvatarStorage(current_app.config["AVATAR_UPLOAD_FOLDER"])


def public_url(filename):
    if not filename:
        return None
    base = current_app.config.get("AVATAR_PUBLIC_BASE_URL", "")
    return (base + "/avatars/" + filename) if base else "/api/avatars/" + filename
