#!/usr/bin/env python3
"""
检查draft目录中的文件
"""
import boto3
import os

s3 = boto3.client(
    's3',
    aws_access_key_id='minioadmin',
    aws_secret_access_key='minioadmin',
    endpoint_url='http://127.0.0.1:9000'
)

bucket = 'skills'
prefix = 'data/skills/test/test-draft-files/draft/'

print(f"检查 draft 目录: {prefix}")
print("="*60)

response = s3.list_objects_v2(Bucket=bucket, Prefix=prefix)

if 'Contents' in response:
    print(f"找到 {len(response['Contents'])} 个文件:")
    for obj in response['Contents']:
        print(f"  - {obj['Key']} ({obj['Size']} bytes)")
else:
    print("❌ Draft 目录为空或不存在!")
