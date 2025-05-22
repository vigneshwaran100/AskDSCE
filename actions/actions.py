from typing import Any, Text, Dict, List
from rasa_sdk import Action, Tracker
from rasa_sdk.executor import CollectingDispatcher
import psycopg2
from psycopg2 import sql, extras, OperationalError, DatabaseError
from datetime import datetime
import logging
import os

# Configure logging
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

class ActionCustomFallback(Action):
    def name(self) -> Text:
        return "action_custom_fallback"

    def run(self, dispatcher: CollectingDispatcher,
            tracker: Tracker,
            domain: Dict[Text, Any]) -> List[Dict[Text, Any]]:
        
        # Get conversation data
        user_message = tracker.latest_message.get('text')
        intent = tracker.latest_message['intent'].get('name')
        confidence = tracker.latest_message['intent'].get('confidence')
        entities = tracker.latest_message.get('entities', [])
        sender_id = tracker.sender_id

        # Debug information
        logger.info(f"Fallback triggered - User: {sender_id}, Message: {user_message}")
        logger.info(f"Detected intent: {intent} (confidence: {confidence})")

        # PostgreSQL connection and storage
        conn = None
        try:
            # Log connection parameters for debugging
            logger.debug("Attempting to connect with these parameters:")
            logger.debug(f"Host: {os.getenv('POSTGRES_HOST', 'localhost')}")
            logger.debug(f"DB: {os.getenv('POSTGRES_DB', 'askdsce')}")
            logger.debug(f"User: {os.getenv('POSTGRES_USER', 'dsce_admin')}")
            logger.debug(f"Port: {os.getenv('POSTGRES_PORT', '5432')}")
            
            # Connection with explicit timeout
            conn = psycopg2.connect(
                host=os.getenv("POSTGRES_HOST", "localhost"),
                database=os.getenv("POSTGRES_DB", "askdsce"),
                user=os.getenv("POSTGRES_USER", "dsce_admin"),
                password=os.getenv("POSTGRES_PASSWORD", "Vicky15@"),
                port=os.getenv("POSTGRES_PORT", "5432"),
                connect_timeout=5
            )
            
            logger.debug(f"Successfully connected to PostgreSQL at: {conn.get_dsn_parameters()}")

            with conn.cursor() as cursor:
                # Check if table exists
                cursor.execute("""
                    SELECT EXISTS (
                        SELECT FROM information_schema.tables 
                        WHERE table_name = 'fallback_queries'
                    );
                """)
                table_exists = cursor.fetchone()[0]
                
                if not table_exists:
                    logger.info("Table 'fallback_queries' doesn't exist, creating it...")
                    # Create table with explicit permissions
                    cursor.execute("""
                        CREATE TABLE fallback_queries (
                            id SERIAL PRIMARY KEY,
                            timestamp TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                            user_id TEXT NOT NULL,
                            user_message TEXT NOT NULL,
                            detected_intent TEXT,
                            confidence FLOAT,
                            entities JSONB,
                            status TEXT DEFAULT 'unresolved'
                        );
                    """)
                    logger.info("Table created successfully")
                    
                    # Grant permissions separately
                    cursor.execute("""
                        GRANT ALL PRIVILEGES ON TABLE fallback_queries TO dsce_admin;
                        GRANT USAGE, SELECT ON SEQUENCE fallback_queries_id_seq TO dsce_admin;
                    """)
                    logger.info("Permissions granted successfully")
                    
                    conn.commit()

                # Insert with explicit verification
                insert_query = """
                INSERT INTO fallback_queries 
                (user_id, user_message, detected_intent, confidence, entities)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id, timestamp
                """
                
                logger.debug(f"Executing insert query: {insert_query}")
                logger.debug(f"With values: {sender_id}, {user_message}, {intent}, {confidence}, {entities}")
                
                cursor.execute(insert_query, (
                    sender_id,
                    user_message,
                    intent,
                    confidence,
                    extras.Json(entities) if entities else None
                ))
                
                # Verify insertion
                inserted_id, timestamp = cursor.fetchone()
                conn.commit()
                
                logger.info(f"Successfully stored query ID: {inserted_id} at {timestamp}")

        except OperationalError as e:
            logger.error(f"Connection failed: {str(e)}", exc_info=True)
            dispatcher.utter_message(text="Our system is temporarily unavailable. Please try again later.")
        except DatabaseError as e:
            logger.error(f"Database operation failed: {str(e)}", exc_info=True)
            if conn:
                conn.rollback()
            dispatcher.utter_message(text="We encountered a system error. Your query wasn't saved.")
        except Exception as e:
            logger.error(f"Unexpected error: {str(e)}", exc_info=True)
            if conn:
                conn.rollback()
        finally:
            if conn:
                conn.close()
                logger.debug("Database connection closed")

        # User response
        dispatcher.utter_message(text="I'm sorry, I didn't understand that. Could you please rephrase?")
        return []

    @staticmethod
    def verify_database_connection():
        """Test method to verify database connectivity"""
        try:
            conn = psycopg2.connect(
                host=os.getenv("POSTGRES_HOST", "localhost"),
                database=os.getenv("POSTGRES_DB", "askdsce"),
                user=os.getenv("POSTGRES_USER", "dsce_admin"),
                password=os.getenv("POSTGRES_PASSWORD", "Vicky15@"),
                port=os.getenv("POSTGRES_PORT", "5432"),
                connect_timeout=3
            )
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                result = cur.fetchone()
                if result and result[0] == 1:
                    return True, "Connection successful"
                return False, "Unexpected query result"
        except Exception as e:
            return False, str(e)
        finally:
            if 'conn' in locals():
                conn.close()

# To test connection separately
if __name__ == "__main__":
    print("Testing database connection...")
    success, message = ActionCustomFallback.verify_database_connection()
    print(f"Connection test: {'✅' if success else '❌'} {message}")
    
    if not success:
        print("\nTroubleshooting steps:")
        print("1. Verify PostgreSQL is running")
        print("2. Check the connection parameters:")
        print(f"   - Host: {os.getenv('POSTGRES_HOST', 'localhost')}")
        print(f"   - Database: {os.getenv('POSTGRES_DB', 'askdsce')}")
        print(f"   - User: {os.getenv('POSTGRES_USER', 'dsce_admin')}")
        print(f"   - Port: {os.getenv('POSTGRES_PORT', '5432')}")
        print("3. Verify the user has proper permissions")
        print("4. Check PostgreSQL logs for connection attempts")