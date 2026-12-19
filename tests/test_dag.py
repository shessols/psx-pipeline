import pytest

pytest.importorskip("airflow", reason="Airflow not installed; DAG test runs where it is")


def test_dag_loads_with_three_tasks():
    from airflow.models import DagBag

    bag = DagBag(dag_folder="dags", include_examples=False)
    assert bag.import_errors == {}
    dag = bag.get_dag("psx_daily_pipeline")
    assert [t.task_id for t in dag.topological_sort()] == ["extract", "transform", "load"]
