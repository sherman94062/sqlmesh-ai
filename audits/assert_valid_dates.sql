AUDIT (
  name assert_valid_dates
);

SELECT *
FROM @this_model
WHERE order_date < '1990-01-01' OR order_date > '2030-01-01';
