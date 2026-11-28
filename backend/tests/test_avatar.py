import io

from PIL import Image


def image_bytes(format="PNG"):
    output = io.BytesIO()
    Image.new("RGB", (800, 400), "red").save(output, format=format)
    output.seek(0)
    return output


def test_avatar_upload_resize_and_delete(client, auth, app):
    response = client.put(
        "/api/me/avatar",
        headers=auth,
        data={"avatar": (image_bytes(), "photo.png")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 200
    url = response.get_json()["avatar_url"]
    served = client.get(url)
    assert served.status_code == 200
    with Image.open(io.BytesIO(served.data)) as result:
        assert result.size == (512, 512)
        assert result.format == "WEBP"
    served.close()

    deleted = client.delete("/api/me/avatar", headers=auth)
    assert deleted.get_json()["avatar_url"] is None
    assert client.get(url).status_code == 404


def test_avatar_rejects_non_image(client, auth):
    response = client.put(
        "/api/me/avatar",
        headers=auth,
        data={"avatar": (io.BytesIO(b"not an image"), "fake.png")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 400
