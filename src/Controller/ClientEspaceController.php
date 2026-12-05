<?php

namespace App\Controller;

use App\Entity\Client;
use Doctrine\DBAL\Connection;
use Doctrine\ORM\EntityManagerInterface;
use Symfony\Bundle\FrameworkBundle\Controller\AbstractController;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\RedirectResponse;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\Routing\Attribute\Route;
use Symfony\Bundle\SecurityBundle\Security;

final class ClientEspaceController extends AbstractController
{
    #[Route('/mon-espace', name: 'app_client_espace')]
    public function index(Connection $connection): Response
    {
        /** @var \App\Entity\User $user */
        $user = $this->getUser();
        $client = $user->getClient();

        $consommations = $connection->fetchAllAssociative(
            'SELECT mois, data_mo, minutes_appel, sms_count, montant_facture, facture_payee
             FROM consommation WHERE client_id = ? ORDER BY mois DESC',
            [$client->getId()]
        );

        return $this->render('client_espace/index.html.twig', [
            'client' => $client,
            'consommations' => $consommations,
        ]);
    }

    #[Route('/mon-espace/edit', name: 'app_client_espace_edit')]
    public function edit(Request $request, EntityManagerInterface $em): Response
    {
        /** @var \App\Entity\User $user */
        $user = $this->getUser();
        $client = $user->getClient();

        if ($request->isMethod('POST')) {
            $client->setNom($request->request->get('nom'));
            $client->setPrenom($request->request->get('prenom'));
            $client->setTelephone($request->request->get('telephone'));
            $client->setGouvernorat($request->request->get('gouvernorat'));
            $client->setTypeAbonnement($request->request->get('typeAbonnement'));

            $em->flush();

            $this->addFlash('success', 'Votre profil a été mis à jour.');

            return $this->redirectToRoute('app_client_espace');
        }

        return $this->render('client_espace/edit.html.twig', [
            'client' => $client,
        ]);
    }

    #[Route('/mon-espace/delete', name: 'app_client_espace_delete', methods: ['POST'])]
    public function delete(Request $request, EntityManagerInterface $em, Connection $connection, Security $security): RedirectResponse
    {
        /** @var \App\Entity\User $user */
        $user = $this->getUser();
        $client = $user->getClient();

        if ($this->isCsrfTokenValid('delete-mon-compte', $request->request->get('_token'))) {
            $clientId = $client->getId();
            $userId = $user->getId();

            // On supprime d'abord tout ce qui référence le client / l'utilisateur,
            // sinon MySQL refuse le DELETE (contraintes de clé étrangère).
            $connection->executeStatement('DELETE FROM consommation WHERE client_id = ?', [$clientId]);
            $connection->executeStatement('DELETE FROM resultats_ml WHERE client_id = ?', [$clientId]);
            $connection->executeStatement('DELETE FROM segments_ml WHERE client_id = ?', [$clientId]);
            $connection->executeStatement('DELETE FROM reset_password_request WHERE user_id = ?', [$userId]);

            $security->logout(false);

            $em->remove($user);
            $em->flush();

            $this->addFlash('success', 'Votre compte a été supprimé.');
        }

        return $this->redirectToRoute('app_home');
    }
}