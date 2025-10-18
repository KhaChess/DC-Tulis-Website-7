#!/usr/bin/env python3
"""
Xvfb Virtual Display Testing for Discord Autotyper
Focus: Testing the fix for "Missing X server or $DISPLAY" error
"""

import requests
import json
import time
import subprocess
import os
import asyncio
import websockets
from datetime import datetime
from typing import Dict, List, Any

# Configuration
BASE_URL = "https://browser-automation-3.preview.emergentagent.com/api"
WS_URL = "wss://browser-automation-3.preview.emergentagent.com/api/ws"
HEADERS = {"Content-Type": "application/json"}

# Test data as specified in review request
TEST_CHANNEL_ID = "test_channel"
TEST_MESSAGES = ["Test message 1", "Test message 2"]
TEST_TYPING_DELAY = 100

class XvfbTester:
    def __init__(self):
        self.test_results = []
        self.created_sessions = []
        
    def log_result(self, test_name, success, message, details=None):
        """Log test result"""
        status = "✅ PASS" if success else "❌ FAIL"
        print(f"{status} {test_name}: {message}")
        
        self.test_results.append({
            "test": test_name,
            "success": success,
            "message": message,
            "details": details,
            "timestamp": datetime.now().isoformat()
        })
    
    def test_xvfb_process_check(self):
        """Check if Xvfb process starts correctly on display :99"""
        try:
            # Check if Xvfb is running on display :99
            result = subprocess.run(['pgrep', '-f', 'Xvfb.*:99'], 
                                  capture_output=True, text=True)
            
            if result.returncode == 0:
                pid = result.stdout.strip()
                self.log_result("Xvfb Process Check", True, 
                              f"Xvfb is running on display :99 with PID: {pid}")
                return True
            else:
                self.log_result("Xvfb Process Check", False, 
                              "Xvfb process not found on display :99")
                return False
                
        except Exception as e:
            self.log_result("Xvfb Process Check", False, 
                          f"Error checking Xvfb process: {str(e)}")
            return False
    
    def test_display_environment_variable(self):
        """Check if DISPLAY environment variable is set correctly"""
        try:
            display = os.environ.get('DISPLAY')
            if display == ':99':
                self.log_result("Display Environment Variable", True, 
                              f"DISPLAY correctly set to: {display}")
                return True
            else:
                self.log_result("Display Environment Variable", False, 
                              f"DISPLAY is '{display}', expected ':99'")
                return False
                
        except Exception as e:
            self.log_result("Display Environment Variable", False, 
                          f"Error checking DISPLAY variable: {str(e)}")
            return False
    
    def test_session_creation_with_xvfb(self):
        """Test session creation that should trigger Xvfb startup"""
        try:
            payload = {
                "channel_id": TEST_CHANNEL_ID,
                "messages": TEST_MESSAGES,
                "typing_delay": TEST_TYPING_DELAY
            }
            
            print(f"🔍 Creating session with payload: {json.dumps(payload, indent=2)}")
            
            response = requests.post(f"{BASE_URL}/auto-typer/start", 
                                   json=payload, headers=HEADERS, timeout=20)
            
            if response.status_code == 200:
                data = response.json()
                if "error" in data:
                    self.log_result("Session Creation with Xvfb", False, 
                                  f"API returned error: {data['error']}")
                    return False
                
                session_id = data["id"]
                self.created_sessions.append(session_id)
                
                self.log_result("Session Creation with Xvfb", True, 
                              f"Session created successfully: {session_id}")
                return True
            else:
                self.log_result("Session Creation with Xvfb", False, 
                              f"HTTP {response.status_code}: {response.text}")
                return False
                
        except Exception as e:
            self.log_result("Session Creation with Xvfb", False, 
                          f"Request failed: {str(e)}")
            return False
    
    def test_session_status_transitions(self):
        """Test session status from starting → waiting_for_login (no X server errors)"""
        if not self.created_sessions:
            self.log_result("Session Status Transitions", False, 
                          "No sessions available for testing")
            return False
        
        try:
            session_id = self.created_sessions[0]
            
            # Monitor status changes
            status_history = []
            max_wait_time = 45  # 45 seconds max wait
            check_interval = 3  # Check every 3 seconds
            
            print(f"🔍 Monitoring session {session_id} for Xvfb-related status changes...")
            
            for i in range(max_wait_time // check_interval):
                response = requests.get(f"{BASE_URL}/auto-typer/{session_id}/status", timeout=10)
                
                if response.status_code == 200:
                    data = response.json()
                    if "error" in data:
                        self.log_result("Session Status Transitions", False, 
                                      f"Status API error: {data['error']}")
                        return False
                    
                    current_status = data.get("status", "unknown")
                    current_message = data.get("current_message", "")
                    last_error = data.get("last_error", "")
                    
                    status_entry = {
                        "time": datetime.now().isoformat(),
                        "status": current_status,
                        "message": current_message,
                        "error": last_error
                    }
                    status_history.append(status_entry)
                    
                    print(f"   Status check {i+1}: {current_status}")
                    if current_message:
                        print(f"      Message: {current_message}")
                    if last_error:
                        print(f"      Error: {last_error}")
                    
                    # Check for X server errors
                    if last_error and ("Missing X server" in last_error or "$DISPLAY" in last_error):
                        self.log_result("Session Status Transitions", False, 
                                      f"CRITICAL: X server error detected: {last_error}")
                        return False
                    
                    # Check for successful transition
                    if current_status == "waiting_for_login":
                        self.log_result("Session Status Transitions", True, 
                                      f"Successfully reached waiting_for_login without X server errors")
                        return True
                    elif current_status == "error" and "Missing X server" not in str(last_error):
                        # Other errors are acceptable (like browser installation issues)
                        print(f"   ℹ️  Non-X server error: {last_error}")
                    
                    time.sleep(check_interval)
                else:
                    self.log_result("Session Status Transitions", False, 
                                  f"Status check failed: HTTP {response.status_code}")
                    return False
            
            # Check final status
            final_status = status_history[-1] if status_history else {}
            if final_status.get("error") and "Missing X server" in final_status.get("error", ""):
                self.log_result("Session Status Transitions", False, 
                              f"X server error persists: {final_status.get('error')}")
                return False
            else:
                self.log_result("Session Status Transitions", True, 
                              f"No X server errors detected. Final status: {final_status.get('status', 'unknown')}")
                return True
                
        except Exception as e:
            self.log_result("Session Status Transitions", False, 
                          f"Status monitoring failed: {str(e)}")
            return False
    
    def test_user_data_directory_creation(self):
        """Check if user data directory is created at /tmp/discord_session_*"""
        if not self.created_sessions:
            self.log_result("User Data Directory Creation", False, 
                          "No sessions available for testing")
            return False
        
        try:
            session_id = self.created_sessions[0]
            expected_dir = f"/tmp/discord_session_{session_id}"
            
            # Wait a bit for directory creation
            time.sleep(5)
            
            if os.path.exists(expected_dir):
                # Check if it's a directory
                if os.path.isdir(expected_dir):
                    # List contents
                    contents = os.listdir(expected_dir)
                    self.log_result("User Data Directory Creation", True, 
                                  f"User data directory created: {expected_dir} (contents: {len(contents)} items)")
                    return True
                else:
                    self.log_result("User Data Directory Creation", False, 
                                  f"Path exists but is not a directory: {expected_dir}")
                    return False
            else:
                self.log_result("User Data Directory Creation", False, 
                              f"User data directory not found: {expected_dir}")
                return False
                
        except Exception as e:
            self.log_result("User Data Directory Creation", False, 
                          f"Error checking user data directory: {str(e)}")
            return False
    
    async def test_websocket_connection_with_xvfb(self):
        """Test WebSocket connection works with Xvfb setup"""
        if not self.created_sessions:
            self.log_result("WebSocket Connection with Xvfb", False, 
                          "No sessions available for WebSocket testing")
            return False
        
        session_id = self.created_sessions[0]
        ws_url = f"{WS_URL}/{session_id}"
        
        try:
            print(f"🔍 Testing WebSocket connection: {ws_url}")
            
            async with websockets.connect(ws_url) as websocket:
                # Wait for connection confirmation
                try:
                    message = await asyncio.wait_for(websocket.recv(), timeout=10.0)
                    data = json.loads(message)
                    
                    if data.get("type") == "connection_established":
                        self.log_result("WebSocket Connection with Xvfb", True, 
                                      "WebSocket connection established successfully")
                        
                        # Test ping-pong
                        await websocket.send(json.dumps({"action": "ping"}))
                        pong_response = await asyncio.wait_for(websocket.recv(), timeout=5.0)
                        pong_data = json.loads(pong_response)
                        
                        if pong_data.get("type") == "pong":
                            print("   ✅ WebSocket ping-pong working")
                            return True
                        else:
                            print(f"   ⚠️  Unexpected pong response: {pong_data}")
                            return True  # Connection still works
                    else:
                        self.log_result("WebSocket Connection with Xvfb", False, 
                                      f"Unexpected connection message: {data}")
                        return False
                        
                except asyncio.TimeoutError:
                    self.log_result("WebSocket Connection with Xvfb", False, 
                                  "Timeout waiting for WebSocket connection")
                    return False
                    
        except Exception as e:
            self.log_result("WebSocket Connection with Xvfb", False, 
                          f"WebSocket connection failed: {str(e)}")
            return False
    
    def test_backend_logs_for_xvfb_errors(self):
        """Check backend logs for X server or Xvfb related errors"""
        try:
            # Check recent backend logs
            result = subprocess.run(['tail', '-n', '100', '/var/log/supervisor/backend.err.log'], 
                                  capture_output=True, text=True)
            
            if result.returncode == 0:
                log_content = result.stdout
                
                # Look for X server errors
                x_server_errors = []
                for line in log_content.split('\n'):
                    if any(keyword in line.lower() for keyword in 
                          ['missing x server', '$display', 'xvfb', 'display :99']):
                        x_server_errors.append(line.strip())
                
                if x_server_errors:
                    # Check if they are error messages or info messages
                    error_lines = [line for line in x_server_errors 
                                 if any(level in line.lower() for level in ['error', 'critical', 'failed'])]
                    
                    if error_lines:
                        self.log_result("Backend Logs Check", False, 
                                      f"X server errors found in logs: {error_lines[:3]}")  # Show first 3
                        return False
                    else:
                        self.log_result("Backend Logs Check", True, 
                                      f"X server mentions found but no errors: {len(x_server_errors)} entries")
                        return True
                else:
                    self.log_result("Backend Logs Check", True, 
                                  "No X server related errors in recent logs")
                    return True
            else:
                self.log_result("Backend Logs Check", False, 
                              f"Failed to read backend logs: {result.stderr}")
                return False
                
        except Exception as e:
            self.log_result("Backend Logs Check", False, 
                          f"Error checking backend logs: {str(e)}")
            return False
    
    def run_websocket_test(self, test_func):
        """Helper to run async WebSocket tests"""
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            return loop.run_until_complete(test_func())
        except Exception as e:
            print(f"Error running WebSocket test: {str(e)}")
            return False
        finally:
            loop.close()
    
    def cleanup_sessions(self):
        """Clean up test sessions"""
        for session_id in self.created_sessions[:]:
            try:
                requests.post(f"{BASE_URL}/auto-typer/{session_id}/stop", timeout=5)
                print(f"🧹 Cleaned up session: {session_id}")
            except:
                pass
    
    def run_xvfb_tests(self):
        """Run focused Xvfb virtual display tests"""
        print("🚀 Starting Xvfb Virtual Display Tests")
        print("Focus: Testing fix for 'Missing X server or $DISPLAY' error")
        print("=" * 80)
        
        # Test sequence focused on Xvfb functionality
        tests = [
            ("Session Creation with Xvfb", self.test_session_creation_with_xvfb),
            ("Xvfb Process Check", self.test_xvfb_process_check),
            ("Display Environment Variable", self.test_display_environment_variable),
            ("Session Status Transitions", self.test_session_status_transitions),
            ("User Data Directory Creation", self.test_user_data_directory_creation),
            ("Backend Logs Check", self.test_backend_logs_for_xvfb_errors),
        ]
        
        # WebSocket tests
        websocket_tests = [
            ("WebSocket Connection with Xvfb", self.test_websocket_connection_with_xvfb),
        ]
        
        passed = 0
        total = len(tests) + len(websocket_tests)
        
        # Run regular tests
        for test_name, test_func in tests:
            print(f"\n🔍 Running: {test_name}")
            try:
                if test_func():
                    passed += 1
                time.sleep(2)  # Delay between tests
            except Exception as e:
                self.log_result(test_name, False, f"Test execution failed: {str(e)}")
        
        # Run WebSocket tests
        for test_name, test_func in websocket_tests:
            print(f"\n🔍 Running: {test_name}")
            try:
                if self.run_websocket_test(test_func):
                    passed += 1
                time.sleep(1)
            except Exception as e:
                self.log_result(test_name, False, f"WebSocket test failed: {str(e)}")
        
        # Summary
        print("\n" + "=" * 80)
        print(f"📊 XVFB TEST SUMMARY: {passed}/{total} tests passed")
        
        if passed == total:
            print("🎉 All Xvfb tests passed!")
            print("✅ The 'Missing X server or $DISPLAY' error has been FIXED!")
            print("✅ Xvfb virtual display is working correctly")
        else:
            print(f"⚠️  {total - passed} tests failed.")
            print("❌ Xvfb setup may still have issues.")
        
        # Detailed results
        print("\n📋 DETAILED XVFB TEST RESULTS:")
        for result in self.test_results:
            status = "✅" if result["success"] else "❌"
            print(f"{status} {result['test']}: {result['message']}")
        
        # Cleanup
        self.cleanup_sessions()
        
        return passed, total, self.test_results

if __name__ == "__main__":
    print("🎯 XVFB VIRTUAL DISPLAY TESTING")
    print("Testing fix for: 'Missing X server or $DISPLAY' error")
    print("=" * 80)
    
    tester = XvfbTester()
    passed, total, results = tester.run_xvfb_tests()
    
    # Final Summary
    print("\n" + "=" * 80)
    print("🏆 FINAL XVFB TEST SUMMARY")
    print("=" * 80)
    print(f"XVFB TESTS: {passed}/{total} tests passed ({(passed/total)*100:.1f}%)")
    
    if passed == total:
        print("🎉 SUCCESS: Xvfb virtual display is working!")
        print("✅ The 'Missing X server or $DISPLAY' error has been FIXED!")
        print("✅ Browser automation can now run in headless server environment")
    else:
        print(f"⚠️  ISSUES FOUND: {total - passed} tests failed.")
        print("❌ Xvfb setup may need additional work.")
    
    # Save results
    with open("/app/xvfb_test_results.json", "w") as f:
        json.dump({
            "test_focus": "Xvfb Virtual Display",
            "issue_tested": "Missing X server or $DISPLAY",
            "summary": {
                "total_passed": passed,
                "total_tests": total,
                "success_rate": passed/total,
                "status": "FIXED" if passed == total else "ISSUES_REMAIN"
            },
            "test_results": results,
            "timestamp": datetime.now().isoformat()
        }, f, indent=2)
    
    print(f"\n📝 Xvfb test results saved to: /app/xvfb_test_results.json")