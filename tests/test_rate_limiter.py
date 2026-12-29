from app.services.rate_limiter import OutboundGuard


def test_rate_limit_blocks_after_max_per_minute_and_resets():
    guard = OutboundGuard(max_per_minute=3)

    assert guard.check_and_record("628111", now=100.0) is True
    assert guard.check_and_record("628111", now=110.0) is True
    assert guard.check_and_record("628111", now=120.0) is True
    # Pesan ke-4 dalam 60 detik harus ditahan
    assert guard.check_and_record("628111", now=130.0) is False
    # Nomor lain tetap aman
    assert guard.check_and_record("628222", now=130.0) is True
    # Setelah > 60 detik dari pesan pertama, kembali diizinkan
    assert guard.check_and_record("628111", now=161.0) is True


def test_typing_delay_respects_toggle_and_bounds():
    disabled = OutboundGuard(typing_enabled=False)
    assert disabled.compute_typing_delay("Halo!") == 0.0

    enabled = OutboundGuard(typing_enabled=True, typing_min_seconds=1.0, typing_max_seconds=2.2)
    short_delay = enabled.compute_typing_delay("Ok")
    long_delay = enabled.compute_typing_delay("A" * 500)
    assert 1.0 <= short_delay <= 2.2
    assert 1.0 <= long_delay <= 2.2


def test_global_outbound_spacing():
    guard = OutboundGuard(min_interval_seconds=1.0)
    first_wait = guard.reserve_global_wait(now=10.0)
    second_wait = guard.reserve_global_wait(now=10.2)
    third_wait = guard.reserve_global_wait(now=15.0)

    assert first_wait == 0.0
    assert 0.7 <= second_wait <= 0.9
    assert third_wait == 0.0
