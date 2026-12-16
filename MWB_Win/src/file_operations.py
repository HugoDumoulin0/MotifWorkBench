"""File operations that tolerate temporary Windows sharing violations."""

import os
import shutil
import time


def retry_file_operation(operation, *args, **kwargs):
    for attempt in range(12):
        try:
            return operation(*args, **kwargs)
        except OSError as error:
            if getattr(error, "winerror", None) not in {32, 33} or attempt == 11:
                raise
            time.sleep(0.1)


def copy_file(source, destination):
    return retry_file_operation(shutil.copy2, source, destination)


def replace_file(source, destination):
    return retry_file_operation(os.replace, source, destination)


def remove_file(path):
    if path.exists():
        retry_file_operation(path.unlink)


def remove_tree(path):
    retry_file_operation(shutil.rmtree, path)
