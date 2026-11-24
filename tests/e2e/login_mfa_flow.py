"""E2E: login com senha errada, senha certa, configuração de MFA com QR, painel e logout.

Pré-requisitos: frontend em http://localhost:3000 com a API, e o usuário admin@tetomed.test
(senha Senha-Demo-Forte-123) sem MFA configurado. Rodar: python tests/e2e/login_mfa_flow.py
"""
import re, sys, time, pyotp
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 1100, "height": 800})
    page.goto("http://localhost:3000/painel")
    assert page.url.endswith("/painel/login"), page.url
    page.fill("#email", "admin@tetomed.test")
    page.fill("#password", "errada")
    page.click("button[type=submit]")
    page.wait_for_selector("[role=alert]")
    print("erro senha:", page.inner_text("[role=alert]"))
    page.fill("#password", "Senha-Demo-Forte-123")
    page.click("button[type=submit]")
    page.wait_for_selector("text=Configure a verificação")
    page.wait_for_selector("img[alt^='QR code']")
    page.screenshot(path="/tmp/mfa-setup.png")
    secret = page.inner_text("code")
    page.fill("#code", pyotp.TOTP(secret).now())
    page.click("button[type=submit]")
    page.wait_for_url("**/painel")
    page.wait_for_selector("text=Olá, Admin Demo")
    page.screenshot(path="/tmp/painel.png")
    print("painel:", page.inner_text("main")[:200].replace("\n"," | "))
    page.click("text=Sair")
    page.wait_for_url("**/painel/login")
    print("logout ok")
    b.close()
