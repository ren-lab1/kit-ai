"""Pure shutdown predicate, shared by controller and regression tests."""


def work_pending(kit):
    local_io = getattr(kit, 'local_io', None)
    if local_io is not None and local_io.busy:
        return True
    corrector = getattr(kit, 'corrector', None)
    if corrector is not None and any(getattr(corrector, field, False) for field in
                                    ('capture_busy', 'paste_pending', 'worker_active')):
        return True
    playback = getattr(kit, 'playback_thread', None)
    if playback is not None and playback.is_alive():
        return True
    return any(worker is not None and worker.isRunning() for worker in
               (getattr(kit, 'worker', None), getattr(kit, 'voice_worker', None),
                getattr(kit, 'history_worker', None), getattr(kit, 'image_worker', None)))


def history_can_clear(kit):
    """Qt results can still be queued after a worker stops running."""
    return not any((kit.quit_pending, kit.history_clearing,
                    getattr(kit, 'reply_in_progress', False),
                    getattr(kit, 'worker', None) is not None,
                    getattr(kit, 'voice_worker', None) is not None))
