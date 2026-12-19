"""Playwright test to verify frontend functionality - Firefox"""
import asyncio
from playwright.async_api import async_playwright

async def test_frontend():
    async with async_playwright() as p:
        browser = await p.firefox.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        # Capture console errors
        console_errors = []
        page.on("console", lambda msg: console_errors.append(msg) if msg.type == "error" else None)
        page.on("pageerror", lambda err: console_errors.append(f"Page error: {err}"))

        # Capture network failures
        network_failures = []
        page.on("response", lambda resp: network_failures.append(resp) if resp.status >= 400 else None)

        try:
            print("Navigating to http://localhost:8000...")
            await page.goto("http://localhost:8000", wait_until="networkidle", timeout=30000)

            # Wait for Phaser to initialize
            await page.wait_for_timeout(3000)

            # Check for auth screen (should show if not logged in)
            print("Checking for auth screen...")
            auth_screen = await page.query_selector("#screen-auth")
            if auth_screen:
                print("✓ Auth screen is visible")
                is_visible = await auth_screen.is_visible()
                print(f"  Auth screen visible: {is_visible}")
            else:
                print("✗ Auth screen not found")

            # Check for game screen
            print("Checking for game screen...")
            game_screen = await page.query_selector("#screen-game")
            if game_screen:
                print("✓ Game screen exists")
                is_visible = await game_screen.is_visible()
                print(f"  Game screen visible: {is_visible}")
            else:
                print("✗ Game screen not found")

            # Check auth toggle link exists
            register_link = await page.query_selector("a.auth-toggle-link[data-target='register']")
            if register_link:
                print("✓ Register toggle link found")
                await register_link.click()
                await page.wait_for_timeout(500)
            else:
                print("✗ Register toggle link not found")

            # Check Phaser canvas
            canvas = await page.query_selector("canvas")
            if canvas:
                print("✓ Phaser canvas found")
            else:
                print("✗ Phaser canvas NOT found")

            # Check for JS errors
            print(f"\nConsole errors: {len(console_errors)}")
            for err in console_errors:
                print(f"  ERROR: {err}")

            print(f"\nNetwork failures: {len(network_failures)}")
            for resp in network_failures:
                print(f"  FAILED: {resp.url} - {resp.status}")

            # Try to register/login
            print("\n--- Testing Auth Flow ---")
            register_tab = await page.query_selector("[data-tab='register']")
            if register_tab:
                await register_tab.click()
                await page.wait_for_timeout(500)

            # Fill register form
            username_input = await page.query_selector("#register-username")
            email_input = await page.query_selector("#register-email")
            password_input = await page.query_selector("#register-password")
            confirm_input = await page.query_selector("#register-confirm")
            register_btn = await page.query_selector("#form-register button[type='submit']")

            if username_input and email_input and password_input and confirm_input and register_btn:
                test_user = f"testuser_{int(asyncio.get_event_loop().time())}"
                await username_input.fill(test_user)
                await email_input.fill(f"{test_user}@test.com")
                await password_input.fill("testpass123")
                await confirm_input.fill("testpass123")
                await register_btn.click()
                await page.wait_for_timeout(2000)
                print("✓ Registration attempted")

            # Check if game screen is now visible
            await page.wait_for_timeout(2000)
            game_screen = await page.query_selector("#screen-game")
            if game_screen:
                is_visible = await game_screen.is_visible()
                print(f"  Game screen visible after auth: {is_visible}")

            # Check for Phaser game initialization
            print("\n--- Testing Phaser Game ---")
            game_ready = await page.evaluate("typeof window.gameScene !== 'undefined' && window.gameScene !== null")
            print(f"  window.gameScene exists: {game_ready}")

            # Check for HUD elements
            gold_count = await page.query_selector("#gold-count")
            gem_count = await page.query_selector("#gem-count")
            production_display = await page.query_selector("#production-display")

            print(f"  Gold count element: {'✓' if gold_count else '✗'}")
            print(f"  Gem count element: {'✓' if gem_count else '✗'}")
            print(f"  Production display: {'✓' if production_display else '✗'}")

            # Test build menu
            if gold_count:
                # Click on empty tile to open build menu
                canvas_box = await canvas.bounding_box()
                if canvas_box:
                    # Click near center of canvas (should be empty tile)
                    await page.mouse.click(
                        canvas_box['x'] + canvas_box['width'] / 2,
                        canvas_box['y'] + canvas_box['height'] / 2
                    )
                    await page.wait_for_timeout(500)

                    build_menu = await page.query_selector("#build-menu")
                    if build_menu:
                        is_visible = await build_menu.is_visible()
                        print(f"  Build menu visible after click: {is_visible}")
                    else:
                        print("  Build menu not found")

            # Test keyboard shortcuts
            print("\n--- Testing Keyboard Shortcuts ---")
            await page.keyboard.press('Escape')
            await page.wait_for_timeout(300)
            print("  ESC pressed")

            # Check for panels
            panels = ['shop-panel', 'upgrades-panel', 'missions-panel', 'achievements-panel', 'friends-panel', 'leaderboard-panel', 'settings-panel', 'profile-panel']
            for panel_id in panels:
                panel = await page.query_selector(f"#{panel_id}")
                if panel:
                    print(f"  Panel {panel_id}: {'✓' if panel else '✗'}")

            print("\n=== TEST SUMMARY ===")
            if len(console_errors) == 0:
                print("✓ NO JAVASCRIPT ERRORS")
            else:
                print(f"✗ {len(console_errors)} JAVASCRIPT ERRORS FOUND")

            if len(network_failures) == 0:
                print("✓ NO NETWORK FAILURES")
            else:
                print(f"✗ {len(network_failures)} NETWORK FAILURES")

        except Exception as e:
            print(f"Test error: {e}")
        finally:
            await browser.close()

if __name__ == "__main__":
    asyncio.run(test_frontend())