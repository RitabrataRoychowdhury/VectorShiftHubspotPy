import { useState, useEffect } from 'react';
import {
    Box,
    Button,
    CircularProgress,
    Typography,
    List,
    ListItem,
    ListItemText,
    Divider
} from '@mui/material';
import axios from 'axios';

export const HubspotIntegration = ({ user, org, integrationParams, setIntegrationParams }) => {
    const [isConnected, setIsConnected] = useState(false);
    const [isConnecting, setIsConnecting] = useState(false);
    const [items, setItems] = useState([]);
    const [loadingItems, setLoadingItems] = useState(false);

    // Function to open OAuth in a new window
    const handleConnectClick = async () => {
        try {
            setIsConnecting(true);
            const formData = new FormData();
            formData.append('user_id', user);
            formData.append('org_id', org);

            // Get the authorization URL
            const response = await axios.post(`http://localhost:8000/integrations/hubspot/authorize`, formData);
            const { authorization_url } = response.data;

            // Open the authorization window
            const newWindow = window.open(authorization_url, 'Hubspot Authorization', 'width=600, height=700');

            // Poll for window close
            const pollTimer = window.setInterval(() => {
                if (newWindow?.closed !== false) { 
                    window.clearInterval(pollTimer);
                    handleWindowClosed();
                }
            }, 200);
        } catch (e) {
            setIsConnecting(false);
            alert(e?.response?.data?.detail || e.message);
        }
    };

    // Function to handle logic when the OAuth window closes
    const handleWindowClosed = async () => {
        try {
            const formData = new FormData();
            formData.append('user_id', user);
            formData.append('org_id', org);
            const response = await axios.post(`http://localhost:8000/integrations/hubspot/credentials`, formData);
            const credentials = response.data;
            if (credentials) {
                setIsConnecting(false);
                setIsConnected(true);
                setIntegrationParams(prev => ({ ...prev, credentials: credentials, type: 'Hubspot' }));
            }
            setIsConnecting(false);
        } catch (e) {
            setIsConnecting(false);
            alert(e?.response?.data?.detail || e.message);
        }
    };

    // Load Hubspot items if connected
    const fetchHubspotItems = async (creds) => {
        setLoadingItems(true);
        try {
            const payload = new URLSearchParams();
            payload.append('credentials', JSON.stringify(creds));
            const response = await axios.post(`http://localhost:8000/integrations/hubspot/get_hubspot_items`, payload, {
                headers: { 'Content-Type': 'application/x-www-form-urlencoded' }
            });
            setItems(response.data);
        } catch (e) {
            alert('Failed to load Hubspot items: ' + (e?.response?.data?.detail || e.message));
        }
        setLoadingItems(false);
    };

    // Initial connection state
    useEffect(() => {
        if (integrationParams?.credentials) {
            setIsConnected(true);
            fetchHubspotItems(integrationParams.credentials);
        }
    // eslint-disable-next-line
    }, []);

    // When connected and credentials change, fetch items again
    useEffect(() => {
        if (isConnected && integrationParams?.credentials) {
            fetchHubspotItems(integrationParams.credentials);
        }
        // eslint-disable-next-line
    }, [isConnected, integrationParams?.credentials]);

    return (
        <>
        <Box sx={{mt: 2}}>
            <Typography variant="h6" gutterBottom>Parameters</Typography>
            <Box display='flex' alignItems='center' justifyContent='center' sx={{mt: 2}}>
                <Button 
                    variant='contained' 
                    onClick={isConnected ? () => {} : handleConnectClick}
                    color={isConnected ? 'success' : 'primary'}
                    disabled={isConnecting}
                    style={{
                        pointerEvents: isConnected ? 'none' : 'auto',
                        cursor: isConnected ? 'default' : 'pointer',
                        opacity: isConnected ? 1 : undefined
                    }}
                >
                    {isConnected ? 'Hubspot Connected' : isConnecting ? <CircularProgress size={20} /> : 'Connect to Hubspot'}
                </Button>
            </Box>
            {isConnected && (
                <Box sx={{mt: 4}}>
                    <Typography variant="subtitle1" gutterBottom>Hubspot Contacts</Typography>
                    {loadingItems ? (
                        <Box display="flex" justifyContent="center"><CircularProgress size={28} /></Box>
                    ) : items && items.length > 0 ? (
                        <List dense>
                            {items.map((item, idx) => (
                                <div key={item.id}>
                                    <ListItem>
                                        <ListItemText
                                            primary={item.name}
                                            secondary={
                                                <>
                                                    {item.email && <span>Email: {item.email}</span>}
                                                    {item.firstname && <span> | First Name: {item.firstname}</span>}
                                                    {item.lastname && <span> | Last Name: {item.lastname}</span>}
                                                </>
                                            }
                                        />
                                    </ListItem>
                                    {idx < items.length - 1 && <Divider component="li" />}
                                </div>
                            ))}
                        </List>
                    ) : (
                        <Typography variant="body2" color="text.secondary">No contacts found.</Typography>
                    )}
                </Box>
            )}
        </Box>
        </>
    );
};