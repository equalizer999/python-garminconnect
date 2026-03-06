[![GitHub Release][releases-shield]][releases]
[![GitHub Activity][commits-shield]][commits]
[![License][license-shield]](LICENSE)
![Project Maintenance][maintenance-shield]

[![Donate via PayPal](https://img.shields.io/badge/Donate-PayPal-blue.svg?style=for-the-badge&logo=paypal)](https://www.paypal.me/cyberjunkynl/)
[![Sponsor on GitHub](https://img.shields.io/badge/Sponsor-GitHub-red.svg?style=for-the-badge&logo=github)](https://github.com/sponsors/cyberjunky)

# Python: Garmin Connect

The Garmin Connect API library comes with two examples:

- **`example.py`** - Simple getting-started example showing authentication, token storage, and basic API calls
- **`demo.py`** - Comprehensive demo providing access to **105+ API methods** organized into **12 categories** for easy navigation

Note: The demo menu is generated dynamically; exact options may change between releases.

```bash
$ ./demo.py
🏃‍♂️ Full-blown Garmin Connect API Demo - Main Menu
==================================================
Select a category:

  [1] 👤 User & Profile
  [2] 📊 Daily Health & Activity
  [3] 🔬 Advanced Health Metrics
  [4] 📈 Historical Data & Trends
  [5] 🏃 Activities & Workouts
  [6] ⚖️ Body Composition & Weight
  [7] 🏆 Goals & Achievements
  [8] ⌚ Device & Technical
  [9] 🎽 Gear & Equipment
  [0] 💧 Hydration & Wellness
  [a] 🔧 System & Export
  [b] 📅 Training plans

  [q] Exit program

Make your selection:
```

## API Coverage Statistics

- **Total API Methods**: 105+ unique endpoints (snapshot)
- **Categories**: 12 organized sections
- **User & Profile**: 4 methods (basic user info, settings)
- **Daily Health & Activity**: 9 methods (today's health data)
- **Advanced Health Metrics**: 11 methods (fitness metrics, HRV, VO2, training readiness)
- **Historical Data & Trends**: 9 methods (date range queries, weekly aggregates)
- **Activities & Workouts**: 28 methods (comprehensive activity and workout management)
- **Body Composition & Weight**: 8 methods (weight tracking, body composition)
- **Goals & Achievements**: 15 methods (challenges, badges, goals)
- **Device & Technical**: 7 methods (device info, settings)
- **Gear & Equipment**: 8 methods (gear management, tracking)
- **Hydration & Wellness**: 9 methods (hydration, blood pressure, menstrual)
- **System & Export**: 4 methods (reporting, logout, GraphQL)
- **Training Plans**: 3 methods

### Interactive Features

- **Enhanced User Experience**: Categorized navigation with emoji indicators
- **Smart Data Management**: Interactive weigh-in deletion with search capabilities
- **Comprehensive Coverage**: All major Garmin Connect features are accessible
- **Error Handling**: Robust error handling with user-friendly prompts
- **Data Export**: JSON export functionality for all data types

[![Donate via PayPal](https://img.shields.io/badge/Donate-PayPal-blue.svg?style=for-the-badge&logo=paypal)](https://www.paypal.me/cyberjunkynl/)
[![Sponsor on GitHub](https://img.shields.io/badge/Sponsor-GitHub-red.svg?style=for-the-badge&logo=github)](https://github.com/sponsors/cyberjunky)

A comprehensive Python3 API wrapper for Garmin Connect, providing access to health, fitness, and device data.

## 📖 About

This library enables developers to programmatically access Garmin Connect data including:

- **Health Metrics**: Heart rate, sleep, stress, body composition, SpO2, HRV
- **Activity Data**: Workouts, scheduled workouts, exercises, training status, performance metrics
- **Device Information**: Connected devices, settings, alarms, solar data
- **Goals & Achievements**: Personal records, badges, challenges, race predictions
- **Historical Data**: Trends, progress tracking, date range queries

Compatible with all Garmin Connect accounts. See <https://connect.garmin.com/>

## 📦 Installation

Install from PyPI:

```bash
python3 -m pip install --upgrade pip
python3 -m pip install garminconnect
```

## 🤖 MCP Server (AI Integration)

The package includes a built-in [Model Context Protocol (MCP)](https://modelcontextprotocol.io/)
server that exposes **all** Garmin Connect API calls as MCP tools.  This lets AI
assistants (Claude Desktop, Cursor, VS Code with Copilot, etc.) query and manage
your Garmin Connect data directly.

### Installation

Install the package with the optional `mcp` extra:

```bash
pip install "garminconnect[mcp]"
```

### Quick Start

**Step 1 – Choose your authentication method**

*Option A – Token files (recommended for regular use)*

Run `example.py` once to obtain and save OAuth tokens:

```bash
pip install "garminconnect[example]"
python example.py   # follow the prompts; tokens are saved to ~/.garminconnect
```

*Option B – Email + password (no pre-existing tokens needed)*

Pass credentials directly on the command line (see §CLI arguments below).
This is the simplest option when embedding credentials in an MCP client
configuration file.

**Step 2 – Start the MCP server**

```bash
# Token-file auth (default path ~/.garminconnect):
garminconnect-mcp

# Explicit token-store path:
garminconnect-mcp --tokenstore /path/to/.garminconnect

# Email + password (tokens are created automatically on first login):
garminconnect-mcp --email user@example.com --password secret

# python -m also works:
python -m garminconnect.mcp_server --email user@example.com --password secret
```

**Step 3 – Configure your MCP client**

Add the server to your MCP client's configuration file.

**Claude Desktop** – `~/Library/Application Support/Claude/claude_desktop_config.json`
(macOS) or `%APPDATA%\Claude\claude_desktop_config.json` (Windows):

```json
{
  "mcpServers": {
    "garmin": {
      "command": "garminconnect-mcp",
      "args": ["--email", "user@example.com", "--password", "secret"]
    }
  }
}
```

Or use a stored token directory instead of passing credentials:

```json
{
  "mcpServers": {
    "garmin": {
      "command": "garminconnect-mcp",
      "args": ["--tokenstore", "/path/to/.garminconnect"]
    }
  }
}
```

Or supply credentials through environment variables if you prefer not to put
them in the config file:

```json
{
  "mcpServers": {
    "garmin": {
      "command": "garminconnect-mcp",
      "env": {
        "GARMIN_EMAIL": "user@example.com",
        "GARMIN_PASSWORD": "secret"
      }
    }
  }
}
```

### CLI Arguments

| Argument | Description |
|----------|-------------|
| `--email EMAIL` | Garmin Connect account e-mail address. |
| `--password PASSWORD` | Garmin Connect account password. |
| `--tokenstore PATH` | Directory containing stored OAuth tokens (default: `~/.garminconnect`). |
| `--transport {stdio,sse}` | MCP transport to use (default: `stdio`). |

### Authentication

Credentials are resolved in this priority order:

| Priority | Source | Details |
|----------|--------|---------|
| 1 (highest) | **CLI arguments** | `--email` / `--password` / `--tokenstore` passed at startup. Ideal for MCP client config files. |
| 2 | **Environment variables** | `GARMIN_EMAIL`, `GARMIN_PASSWORD`, `GARMINTOKENS`. |
| 3 | **Token files only** | Loads from `~/.garminconnect` (or `GARMINTOKENS` path) when no email/password are available. |

Once authenticated, the server reuses the same session for all subsequent tool
calls in that process.

### Available Tools (75+)

The MCP server exposes the complete Garmin Connect API surface, organized into
categories:

| Category | Tools |
|----------|-------|
| **User & Profile** | `get_full_name`, `get_unit_system`, `get_user_profile`, `get_userprofile_settings` |
| **Daily Summary & Steps** | `get_user_summary`, `get_stats`, `get_steps_data`, `get_floors`, `get_daily_steps`, `get_weekly_steps`, `get_weekly_stress`, `get_weekly_intensity_minutes` |
| **Heart Rate** | `get_heart_rates` |
| **Body & Weight** | `get_stats_and_body`, `get_body_composition`, `get_weigh_ins`, `get_daily_weigh_ins`, `add_weigh_in`, `delete_weigh_in` |
| **Blood Pressure** | `get_blood_pressure`, `set_blood_pressure`, `delete_blood_pressure` |
| **Body Battery** | `get_body_battery`, `get_body_battery_events` |
| **Hydration** | `get_hydration_data`, `add_hydration_data` |
| **Sleep & Stress** | `get_sleep_data`, `get_stress_data`, `get_all_day_stress`, `get_all_day_events`, `get_respiration_data`, `get_spo2_data`, `get_hrv_data`, `get_intensity_minutes_data`, `get_rhr_day`, `get_lifestyle_logging_data` |
| **Fitness Metrics** | `get_max_metrics`, `get_training_readiness`, `get_morning_training_readiness`, `get_training_status`, `get_endurance_score`, `get_race_predictions`, `get_fitnessage_data`, `get_hill_score`, `get_lactate_threshold`, `get_cycling_ftp`, `get_personal_record` |
| **Devices** | `get_devices`, `get_device_settings`, `get_primary_training_device`, `get_device_solar_data`, `get_device_alarms`, `get_device_last_used` |
| **Activities** | `count_activities`, `get_activities`, `get_activities_fordate`, `get_activities_by_date`, `get_last_activity`, `get_activity`, `get_activity_details`, `get_activity_splits`, `get_activity_typed_splits`, `get_activity_split_summaries`, `get_activity_weather`, `get_activity_hr_in_timezones`, `get_activity_power_in_timezones`, `get_activity_exercise_sets`, `get_activity_gear`, `get_activity_types`, `set_activity_name`, `delete_activity`, `get_progress_summary_between_dates`, `create_manual_activity`, `download_activity` |
| **Gear** | `get_gear`, `get_gear_stats`, `get_gear_defaults`, `get_gear_activities`, `add_gear_to_activity`, `remove_gear_from_activity` |
| **Goals** | `get_goals` |
| **Badges & Challenges** | `get_earned_badges`, `get_available_badges`, `get_in_progress_badges`, `get_adhoc_challenges`, `get_badge_challenges`, `get_available_badge_challenges`, `get_non_completed_badge_challenges`, `get_inprogress_virtual_challenges` |
| **Workouts** | `get_workouts`, `get_workout_by_id`, `get_scheduled_workout_by_id` |
| **Training Plans** | `get_training_plans`, `get_training_plan_by_id`, `get_adaptive_training_plan_by_id` |
| **Menstrual & Pregnancy** | `get_menstrual_data_for_date`, `get_menstrual_calendar_data`, `get_pregnancy_summary` |
| **Misc** | `request_reload` |

### Example Prompts for AI Assistants

Once the server is running you can ask your AI assistant things like:

- *"How many steps did I take yesterday?"*
- *"What was my resting heart rate this week?"*
- *"Show me my sleep data for the last 7 days."*
- *"List my last 5 activities."*
- *"What is my current VO2 max?"*
- *"How much water did I drink today?"*

## Run demo software (recommended)

```bash
python3 -m venv .venv --copies
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install pdm
pdm install --group :example

# Run the simple example
python3 ./example.py

# Run the comprehensive demo
python3 ./demo.py
```


## 🛠️ Development

Set up a development environment for contributing:

> **Note**: This project uses [PDM](https://pdm.fming.dev/) for modern Python dependency management and task automation. All development tasks are configured as PDM scripts in `pyproject.toml`. The Python interpreter is automatically configured to use `.venv/bin/python` when you create the virtual environment.

**Environment Setup:**

> **⚠️ Important**: On externally-managed Python environments (like Debian/Ubuntu), you must create a virtual environment before installing PDM to avoid system package conflicts.

```bash
# 1. Create and activate a virtual environment
python3 -m venv .venv --copies
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# 2. Install PDM (Python Dependency Manager)
pip install pdm

# 3. Install all development dependencies
pdm install --group :all

# 4. Install optional tools for enhanced development experience
pip install "black[jupyter]" codespell pre-commit

# 5. Setup pre-commit hooks (optional)
pre-commit install --install-hooks
```

**Alternative for System-wide PDM Installation:**
```bash
# Install PDM via pipx (recommended for system-wide tools)
python3 -m pip install --user pipx
pipx install pdm

# Then proceed with project setup
pdm install --group :all
```

**Available Development Commands:**
```bash
pdm run format      # Auto-format code (isort, black, ruff --fix)
pdm run lint        # Check code quality (isort, ruff, black, mypy)
pdm run codespell   # Check spelling errors (install codespell if needed)
pdm run test        # Run test suite
pdm run testcov     # Run tests with coverage report
pdm run all         # Run all checks
pdm run clean      # Clean build artifacts and cache files
pdm run build      # Build package for distribution
pdm run publish    # Build and publish to PyPI
```

**View all available commands:**
```bash
pdm run --list     # Display all available PDM scripts
```

**Code Quality Workflow:**
```bash
# Before making changes
pdm run lint       # Check current code quality

# After making changes
pdm run format     # Auto-format your code
pdm run lint       # Verify code quality
pdm run codespell  # Check spelling
pdm run test       # Run tests to ensure nothing broke
```

Run these commands before submitting PRs to ensure code quality standards.

## 🔐 Authentication

The library uses the same OAuth authentication as the official Garmin Connect app via [Garth](https://github.com/matin/garth).

**Key Features:**
- Login credentials valid for one year (no repeated logins)
- Secure OAuth token storage
- Same authentication flow as official app

**Advanced Configuration:**
```python
# Optional: Custom OAuth consumer (before login)
import os
import garth
garth.sso.OAUTH_CONSUMER = {
    'key': os.getenv('GARTH_OAUTH_KEY', '<YOUR_KEY>'),
    'secret': os.getenv('GARTH_OAUTH_SECRET', '<YOUR_SECRET>'),
}
# Note: Set these env vars securely; placeholders are non-sensitive.
```

**Token Storage:**
Tokens are automatically saved to `~/.garminconnect` directory for persistent authentication.
For security, ensure restrictive permissions:

```bash
chmod 700 ~/.garminconnect
chmod 600 ~/.garminconnect/* 2>/dev/null || true
```

## 🧪 Testing

Run the test suite to verify functionality:

**Prerequisites:**

Create tokens in ~/.garminconnect by running the example program.

```bash
# Install development dependencies
pdm install --group :all
```

**Run Tests:**

```bash
pdm run test        # Run all tests
pdm run testcov     # Run tests with coverage report
```

Optional: keep test tokens isolated

```bash
export GARMINTOKENS="$(mktemp -d)"
python3 ./example.py # create fresh tokens for tests
pdm run test
```

**Note:** Tests automatically use `~/.garminconnect` as the default token file location. You can override this by setting the `GARMINTOKENS` environment variable. Run `example.py` first to generate authentication tokens for testing.

**For Developers:** Tests use VCR cassettes to record/replay HTTP interactions. If tests fail with authentication errors, ensure valid tokens exist in `~/.garminconnect`

## 📦 Publishing

For package maintainers:

**Setup PyPI credentials:**

```bash
pip install twine
# Edit with your preferred editor, or create via here-doc:
# cat > ~/.pypirc <<'EOF'
# [pypi]
# username = __token__
# password = <PyPI_API_TOKEN>
# EOF
```

```ini
[pypi]
username = __token__
password = <PyPI_API_TOKEN>
```

Recommended: use environment variables and restrict file perms

```bash
chmod 600 ~/.pypirc
export TWINE_USERNAME="__token__"
export TWINE_PASSWORD="<PyPI_API_TOKEN>"
```

**Publish new version:**

```bash
pdm run publish    # Build and publish to PyPI
```

**Alternative publishing steps:**

```bash
pdm run build      # Build package only
pdm publish        # Publish pre-built package
```

## 🤝 Contributing

We welcome contributions! Here's how you can help:

- **Report Issues**: Bug reports and feature requests via GitHub issues
- **Submit PRs**: Code improvements, new features, documentation updates
- **Testing**: Help test new features and report compatibility issues
- **Documentation**: Improve examples, add use cases, fix typos

**Before Contributing:**
1. Set up development environment (`pdm install --group :all`)
2. Execute code quality checks (`pdm run format && pdm run lint`)
3. Test your changes (`pdm run test`)
4. Follow existing code style and patterns

**Development Workflow:**
```bash
# 1. Setup environment (with virtual environment)
python3 -m venv .venv --copies
source .venv/bin/activate
pip install pdm
pdm install --group :all

# 2. Make your changes
# ... edit code ...

# 3. Quality checks
pdm run format     # Auto-format code
pdm run lint       # Check code quality
pdm run test       # Run tests

# 4. Submit PR
git commit -m "Your changes"
git push origin your-branch
```

### Jupyter Notebook

Explore the API interactively with our [reference notebook](https://github.com/cyberjunky/python-garminconnect/blob/master/reference.ipynb).

### Python Code Examples

```python
from garminconnect import Garmin
import os

# Initialize and login
client = Garmin(
    os.getenv("GARMIN_EMAIL", "<YOUR_EMAIL>"),
    os.getenv("GARMIN_PASSWORD", "<YOUR_PASSWORD>")
)
client.login()

# Get today's stats
from datetime import date
_today = date.today().strftime('%Y-%m-%d')
stats = client.get_stats(_today)

# Get heart rate data
hr_data = client.get_heart_rates(_today)
print(f"Resting HR: {hr_data.get('restingHeartRate', 'n/a')}")
```

### Additional Resources
- **Simple Example**: [example.py](https://raw.githubusercontent.com/cyberjunky/python-garminconnect/master/example.py) - Getting started guide
- **Comprehensive Demo**: [demo.py](https://raw.githubusercontent.com/cyberjunky/python-garminconnect/master/demo.py) - All 105+ API methods
- **API Documentation**: Comprehensive method documentation in source code
- **Test Cases**: Real-world usage examples in `tests/` directory

## 🙏 Acknowledgments

Special thanks to all contributors who have helped improve this project:

- **Community Contributors**: Bug reports, feature requests, and code improvements
- **Issue Reporters**: Helping identify and resolve compatibility issues
- **Feature Developers**: Adding new API endpoints and functionality
- **Documentation Authors**: Improving examples and user guides

This project thrives thanks to community involvement and feedback.

## 💖 Support This Project

If you find this library useful for your projects, please consider supporting its continued development and maintenance:

### 🌟 Ways to Support

- **⭐ Star this repository** - Help others discover the project
- **💰 Financial Support** - Contribute to development and hosting costs
- **🐛 Report Issues** - Help improve stability and compatibility
- **📖 Spread the Word** - Share with other developers

### 💳 Financial Support Options

[![Donate via PayPal](https://img.shields.io/badge/Donate-PayPal-blue.svg?style=for-the-badge&logo=paypal)](https://www.paypal.me/cyberjunkynl/)
[![Sponsor on GitHub](https://img.shields.io/badge/Sponsor-GitHub-red.svg?style=for-the-badge&logo=github)](https://github.com/sponsors/cyberjunky)

**Why Support?**
- Keeps the project actively maintained
- Enables faster bug fixes and new features
- Supports infrastructure costs (testing, AI, CI/CD)
- Shows appreciation for hundreds of hours of development

Every contribution, no matter the size, makes a difference and is greatly appreciated! 🙏

[releases-shield]: https://img.shields.io/github/release/cyberjunky/python-garminconnect.svg?style=for-the-badge
[releases]: https://github.com/cyberjunky/python-garminconnect/releases
[commits-shield]: https://img.shields.io/github/commit-activity/y/cyberjunky/python-garminconnect.svg?style=for-the-badge
[commits]: https://github.com/cyberjunky/python-garminconnect/commits/main
[license-shield]: https://img.shields.io/github/license/cyberjunky/python-garminconnect.svg?style=for-the-badge
[maintenance-shield]: https://img.shields.io/badge/maintainer-cyberjunky-blue.svg?style=for-the-badge
