You are about to debug the fastapi text2sql API.
Command to run is "uvicorn --app-dir src main:app"
This will start the app at port 8000
You are to use http://localhost:8000/mcp/text2sql endpoint, authorizing with bearer token stored in "token" file in "test" folder
Use the following POST body format - {"query": "<<request text>>",   "reset_chat": false,  "dashboard_id": null, "max_retries": 2}
Read "text2sql_propmpts.txt" file for requests and responses. Rows marked with "Q" contain requests text, row immediately after starting with "A" is an expected answer to that call. 
for every "Q" row, execute a POST call to specified endpoint, wait for response, read the response's "content" field and see if answer to that row fits the response. Treat ellpisis as "response will contain more text but the details are insignificant"
Pay close attention to matching number of entities
Provide exact response in summary when answer does not match
Continue for all rows in prompts file, provide a summary
Watch for errors in application log, highlight in the summary, fix