import sqlglot
from sqlglot import exp

FORBIDDEN_KEYWORDS = {
    "insert", "update", "delete", "drop",
    "alter", "truncate", "create", "grant", "revoke", "union"
    
}

def validate_sql(sql: str):
    """
    Robust SQL validation using an AST parser (sqlglot).
    Ensures the query is a single SELECT statement and contains no destructive clauses.
    """
    try:
        # 1. Transpile/Parse to ensure it's valid SQL syntax
        # We use postgres as the dialect since that's what the app uses.
        parsed_list = sqlglot.parse(sql, read="postgres")
        
        if not parsed_list:
            raise Exception("❌ Empty or invalid SQL query.")
            
        if len(parsed_list) > 1:
             raise Exception("❌ Multiple SQL statements detected. Only one SELECT is allowed.")
             
        parsed = parsed_list[0]
        
        # 2. Ensure it's a SELECT statement at the root
        if not isinstance(parsed, exp.Select):
            raise Exception("❌ Only SELECT queries are allowed.")

        # 3. Deep-walk the AST to check for forbidden expressions
        # This catches hidden updates or deletions inside CTEs or subqueries.
        for node in parsed.find_all(exp.Expression):
            # sqlglot expressions have a 'key' or 'arg_key' which identifies the type
            if node.key in FORBIDDEN_KEYWORDS:
                raise Exception(f"❌ Forbidden expression detected: {node.key}")
            
        return True
    except sqlglot.errors.SqlglotError as e:
        raise Exception(f"❌ Invalid SQL syntax: {str(e)}")
    except Exception as e:
        # Log this on the server side in a real app
        raise e
