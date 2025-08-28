# Foundation REST API
import os

from foundation import Foundation

with Foundation(
    server_url="https://dev.meshx.dev",
    bearer=os.getenv(
        "TOANFNDTN_BEARER",
        "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJmbmR0biIsImV4cCI6MTc1NjMwMTQ1MywiaWF0IjoxNzU2MjgzNDUyLCJzdWIiOiIyNzdmN2E3My0xYWM5LTNjZTItNDE1Zi0wZWJjZGI3MzNiOTAiLCJhY3RpdmUiOnRydWV9.62papM2e50eN3H2sOB1qnsJy4rwhQLrVj8D0QjopRAE",
    ),
) as f_client:

    f_client.data_product.

    res = f_client.data_product.get_entities_api_data_data_product_list_get(
        x_org="root"
    )
    # Handle response
    print(res)
