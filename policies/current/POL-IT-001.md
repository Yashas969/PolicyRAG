---
id: POL-IT-001
title: Password and Device Security Policy
department: IT
version: 1.0
effective_date: 2026-03-01
status: Active
access_level: Employee
---

# Password and Device Security Policy (Version 1.0 - Active Authoritative Version)

## 1. Purpose & Scope
This policy defines enterprise standards for authentication, password complexity, device endpoint management, and incident response across all organizational hardware and systems.

## 2. Password Requirements & Complexity
- **Minimum Length**: All user account passwords must be at least fourteen (14) characters long.
- **Character Composition**: Passwords must contain characters from at least three (3) of the following categories:
  1. Uppercase letters (A-Z)
  2. Lowercase letters (a-z)
  3. Numeric digits (0-9)
  4. Special symbols and punctuation (!@#$%^&*()_+-=[]{})
- **Password Expiration**: Passwords expire and must be changed every ninety (90) calendar days.
- **Password History**: Users cannot reuse any of their previous ten (10) passwords.
- **Account Lockout**: User accounts lock automatically after five (5) consecutive failed authentication attempts.

## 3. Multi-Factor Authentication (MFA)
- Multi-factor authentication is strictly mandatory for all employees accessing corporate email, internal networks, VPN, cloud services, and production environments.
- Approved MFA factors: Time-based One-Time Password (TOTP) authenticator apps (e.g., Microsoft Authenticator, Google Authenticator) or FIDO2 hardware security keys (e.g., YubiKey).
- SMS-based or voice call MFA is explicitly prohibited due to SIM-swapping vulnerabilities.

## 4. Device Security & Screen Lock Timeout
- Workstations and laptops must enforce an automatic screen lock after five (5) minutes of user inactivity.
- Devices must have full disk encryption enabled (BitLocker with TPM on Windows; FileVault on macOS).
- Employees must never leave unlocked devices unattended in shared or public areas.
- USB storage drives and unauthorized external media are blocked by endpoint device control policies.

## 5. Lost Device Reporting & Incident Handling
- If any corporate laptop, mobile phone, or hardware security token is lost, misplaced, or stolen, the employee must report the incident to IT Support and Security Operations within two (2) hours of discovery.
- IT Security will initiate immediate remote device lock and cryptographic wipe protocols.
