from okta.tdi.external.common.aws.s3 import bucket_and_key


def test_bucket_and_key():
    assert bucket_and_key("s3://my-bucket/my/key") == ("my-bucket", "my/key")
    assert bucket_and_key("s3://my-bucket/my/key/") == ("my-bucket", "my/key/")
    assert bucket_and_key("s3://my-bucket/my/key/file.txt") == ("my-bucket", "my/key/file.txt")
    assert bucket_and_key("s3://my-bucket/") == ("my-bucket", "")
    assert bucket_and_key("s3://my-bucket") == ("my-bucket", "")
