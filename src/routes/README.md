### routes/data.py
The route checks if there is a result in cache for user and params. If yes, return it.
    - check cache -> cache service

If not, fetch the data. Creating a tasks to get the result.

On return, the task needs to write in the cache and task 

On return, the task writes  
    - get data service -> dataService invokes 
    - create task -> task Service
    - return taskId

-------


| API| 
| Cache | Task Servie|