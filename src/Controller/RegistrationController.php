<?php

namespace App\Controller;

use App\Entity\Client;
use App\Entity\User;
use App\Form\RegistrationFormType;
use Doctrine\ORM\EntityManagerInterface;
use Symfony\Bundle\FrameworkBundle\Controller\AbstractController;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\PasswordHasher\Hasher\UserPasswordHasherInterface;
use Symfony\Component\Routing\Attribute\Route;

class RegistrationController extends AbstractController
{
    #[Route('/register', name: 'app_register')]
    public function register(Request $request, UserPasswordHasherInterface $userPasswordHasher, EntityManagerInterface $entityManager): Response
    {
        $user = new User();
        $user->setRoles(['ROLE_CLIENT']);

        $form = $this->createForm(RegistrationFormType::class, $user);
        $form->handleRequest($request);

        if ($form->isSubmitted() && $form->isValid()) {
            /** @var string $plainPassword */
            $plainPassword = $form->get('plainPassword')->getData();

            // encode the plain password
            $user->setPassword($userPasswordHasher->hashPassword($user, $plainPassword));

            // création de l'entité Client liée avec les champs métier
            $client = new Client();
            $client->setNom($form->get('nom')->getData());
            $client->setPrenom($form->get('prenom')->getData());
            $client->setTelephone($form->get('telephone')->getData());
            $client->setGouvernorat($form->get('gouvernorat')->getData());
            $client->setTypeAbonnement($form->get('typeAbonnement')->getData());
            $client->setDateInscription(new \DateTimeImmutable());

            $user->setClient($client);

            $entityManager->persist($user);
            $entityManager->persist($client);
            $entityManager->flush();

            return $this->redirectToRoute('app_client_espace');
        }

        return $this->render('registration/register.html.twig', [
            'registrationForm' => $form,
        ]);
    }
}