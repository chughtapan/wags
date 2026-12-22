def score(task_id, folder):
    from appworld.apps import get_all_apps
    from appworld.common.imports import import_models_module
    from appworld.evaluator import evaluate_task

    for app in get_all_apps():
        import_models_module(app)
    return evaluate_task(task_id=task_id, experiment_name=str(folder), suppress_errors=True, save_report=True).success
