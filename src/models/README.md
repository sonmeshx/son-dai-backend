# A dashboard is a collection of tiles
# A tile is the metadata of a group of metrics.
# A metric is a value from a query to a database.


As a user, I will set a query template to execute. The service storage doesn't really care about the template itself, because the backend does permissions.

The backend can not even give the time because the time depends on the user.

The backend only needs:
- Query
- Query parameters list
- I would keep the templates in the frontend

Then receives the query, populates the parameters with the values, and executes the query. Or simple executes the query.
Rather than post-processing it, just make it transparent. This cleans a ton of shit code.
