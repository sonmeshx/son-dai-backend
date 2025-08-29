import json
import os

from foundation import Foundation

with Foundation(
    server_url="https://dev.meshx.dev",
    bearer=os.getenv(
        "TOANFNDTN_BEARER",
        "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCIsImtpZCI6InJqemNHdWIxODY0cVNFbnhUSnRpTyJ9.eyJpc3MiOiJodHRwczovL21lc2h4LmV1LmF1dGgwLmNvbS8iLCJzdWIiOiJnb29nbGUtb2F1dGgyfDEwMjU0MjE1NzUyOTM0OTY1OTUzMyIsImF1ZCI6WyJodHRwczovL2RhaS1hcGkuZGV2Lm1lc2h4LmRldiIsImh0dHBzOi8vbWVzaHguZXUuYXV0aDAuY29tL3VzZXJpbmZvIl0sImlhdCI6MTc1NjM3MzIyOCwiZXhwIjoxNzU2NDU5NjI4LCJzY29wZSI6Im9wZW5pZCBwcm9maWxlIGVtYWlsIG9mZmxpbmVfYWNjZXNzIiwiYXpwIjoiVHZRZElxN0dyVGxTTTB1cnBwNkdIc0RkMzhZR09pNUgifQ.CmyG9xMmmKg1O_7so7DuzxEDxyV0zyCgshqxVyNoMhMJWMCMyt_IlNlUzItDikc6wJxnYXoar0rqxlrP9FFlO9EVSoSmTte8uCEQCEAltuV6gHr-JqlwfnBbOF-CG_kHEopTQNszgN1elvXVL8r95NsXcomZ5-6FPAZ2wj5w1vgnE7pBmu72RxcnpD2iP0xB_H0clUAvO-ex_IyzzUzFq-7A8dDAE1WIycuTixY6wlUpzLzcG1TugkmjNmNL1M1ro5nYZ1Myp9IaRNlVw4h59dVNAdcKrZg4m7O3EcjjmvjEGwVEBGLte1L0oUM5d4iKaZyE47c1M1xf34Ixqljb1Q",
    ),
) as f_client:
    data_product_list = f_client.data_product.get_entities_api_data_data_product_list_get(
        x_org="root"
    )
    for data_product in data_product_list.data:
        print(data_product.id)
        print(data_product.name)
        print(data_product.description)
        print(data_product.created_at)
        print(data_product.updated_at)
        print(data_product.status)
        print(data_product.owner)
        print(data_product.tags)
    }
