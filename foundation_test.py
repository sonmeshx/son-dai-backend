import asyncio
import json
import os

from foundation import Foundation

with Foundation(
    server_url="https://dev.meshx.dev",
    bearer=os.getenv(
        "TOANFNDTN_BEARER",
        "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCIsImtpZCI6InJqemNHdWIxODY0cVNFbnhUSnRpTyJ9.eyJpc3MiOiJodHRwczovL21lc2h4LmV1LmF1dGgwLmNvbS8iLCJzdWIiOiJnb29nbGUtb2F1dGgyfDEwMjU0MjE1NzUyOTM0OTY1OTUzMyIsImF1ZCI6WyJodHRwczovL2RhaS1hcGkuZGV2Lm1lc2h4LmRldiIsImh0dHBzOi8vbWVzaHguZXUuYXV0aDAuY29tL3VzZXJpbmZvIl0sImlhdCI6MTc1NjkwMDgxNSwiZXhwIjoxNzU2OTg3MjE1LCJzY29wZSI6Im9wZW5pZCBwcm9maWxlIGVtYWlsIG9mZmxpbmVfYWNjZXNzIiwiYXpwIjoiVHZRZElxN0dyVGxTTTB1cnBwNkdIc0RkMzhZR09pNUgifQ.A_HTKN8XaMi69o9O6wvyu2Rex2jdWiQwWxyStZoEHp4FaGHjDzA-2VNkfkDKYc4SKqS0oxH9inkTIHIHx8UBBHLbo3z28CeC1kRy-AiueDn0_ez0PznfvHrRCPuVmxXCvjyyZ4EqWh4z_O4yQic6lMqCCaUb-L5lMtp8qBqgIVO7QCcVcKkuFIGqd5gn56jrhW68p1c_ivY_wnDrUtkmkoF_M-t7OgB4ms0S3-D60AiuTngE0UFAxQdSBPFGaPIzhBsRlPAcMSCSn-4dLzGPQZL1HYMBnpdqkKRw3EnhP_QUFRQIEO1FgsAHomjE1qS0uTqfOcbj9sQkgKwZlF6Cgw",
    ),
) as f_client:
    query = """
        SELECT * FROM iceberg.foundation."excavation_progress_dev_yey53g"
    """

    async def test_query():
        data_product_list = await f_client.data_product.query_data_products_data_api_data_data_product_query_post_async(  # noqa: E501
            x_org="root",
            query=query,
        )
        # print(data_product_list)  # Commented out debug print

    asyncio.run(test_query())
